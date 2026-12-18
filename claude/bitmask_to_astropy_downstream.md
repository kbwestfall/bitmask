# Downstream review: `NDData.mask` and `.flags` in `ccdproc` and `specutils`

Before Phase 5 of [`bitmask_to_astropy_plan.md`](bitmask_to_astropy_plan.md), this review asks
what happens in two packages built on `NDData` once a `BitMask` instance can be an `NDData`
mask, and once `flags` is deprecated. Its findings feed Phase 5 and the APE (Phase 6); the
decisions they need are listed at the end, for
[`bitmask_to_astropy_implementation.md`](bitmask_to_astropy_implementation.md).

Recorded 2026-12-17, against `bitmask` at `9c40f56`.

## How it was checked

Every outcome below was observed by running the package's own functions, not read from its
code.

- **Versions.** `ccdproc` at `30e926f` and `specutils` at `733aaf2` (the user's forks, level
  with upstream), with numpy 2.5.5, astropy 8.0.3, ndcube 2.4.3 and array-api-compat 1.16.0, on
  Python 3.13. They were installed in a scratch environment from local clones, leaving the
  forks untouched. jax has no wheels for the machine (Intel macOS), so the jax-backed paths of
  `ccdproc` were not run.
- **Phase 5 is simulated.** astropy 8.0.3 converts any mask to booleans when it is set, so the
  `BitMask` was put into the private `_mask` attribute, which is what the Phase 5 setter of
  `NDDataArray` (and so `CCDData`) would keep.
- **The mask.** A small class with a retired bit, and values that include an undeclared bit,
  so that each result shows which meaning of "masked" it ended up with: `flagged()`, or "any
  bit set" (`np.asarray(mask, dtype=bool)` under D30), which also counts undeclared bits.
- For `specutils`, the same operations were also run with a plain boolean mask and a plain
  integer mask, for comparison.

The tables below come from three scripts in
[`bitmask_to_astropy_downstream/`](bitmask_to_astropy_downstream/): `probe_ccdproc.py`,
`probe_specutils.py` and `probe_ndcube.py`, each printing one table. They need packages that
are not dependencies of `bitmask`, so they run in a separate environment, built from clones so
that the forks are left untouched (`--local` clones share the forks' objects without changing
them):

```
git clone --local ~/Work/packages/ccdproc ccdproc
git clone --local ~/Work/packages/specutils specutils
git clone --local ~/Work/packages/bitmask bitmask
UV_PYTHON_DOWNLOADS=never uv venv --python 3.13 env
uv pip install --python env/bin/python ./bitmask ./ccdproc ./specutils
env/bin/python bitmask/claude/bitmask_to_astropy_downstream/probe_ccdproc.py
```

`ccdproc`'s `test` extra needs jax, which has no wheels for Intel macOS, so it is left out;
`reproject` and `astroscrappy`, which the probes need, come with `ccdproc` itself.

## `ccdproc`

### Its own mask setter

`ccdproc` no longer relies on astropy's mask setter. `_set_mask`, in
`ccdproc/_ccddata_wrapper_for_array_api.py`, converts every mask with
`xp.asarray(value, dtype=xp.bool, device=...)`, in the array namespace and on the device of the
data. The file describes itself as "a rough draft of the changes that will be needed in
astropy.nddata to adopt the array API". `_set_mask` runs on every copy (`_copy_ccddata`),
slice (`_slice_ccddata`), arithmetic result (`_CCDDataWrapperForArrayAPI`) and combined image.

So a `BitMask` becomes the boolean "any bit set" at the first copy, with no error. The only
signal is the `BitMaskWarning` issued when the mask was created, if it has undeclared bits.

### Results

| Operation | Outcome with a `BitMask` mask |
|---|---|
| `ccd.copy()`, `ccd[1:3, 1:3]`, `ccd.add(ccd)` | Boolean, any bit set |
| `ccd_process(ccd)` (with or without `gain`) | Boolean, any bit set |
| `trim_image`, `subtract_overscan` | Boolean, any bit set |
| `subtract_bias`, `subtract_dark` (master with a `BitMask`, a boolean or no mask) | Boolean, any bit set |
| `flat_correct`, `gain_correct`, `transform_image` | Boolean, any bit set |
| `cosmicray_median` | Boolean, any bit set |
| `Combiner(...).average_combine()`, `combine(..., method="median")`, `combine(output_file=...)` | Boolean, any bit set |
| `block_reduce`, `block_average`, `block_replicate` | No mask, with `ccdproc`'s usual warning (the same for any mask) |
| `rebin` (deprecated) | Boolean, of the new shape |
| `cosmicray_lacosmic` | `TypeError`: "PixelMask is not a supported array type" (`_to_numpy(ccd.mask)`) |
| `wcs_project` | The same `TypeError` |
| `ccd_process(ccd, bad_pixel_mask=BitMask)` | `TypeError`: "bad_pixel_mask is not None or an array." (`_is_array`) |
| `ccd.write(...)` | `AttributeError`: no `astype` (astropy's `to_hdu`; Phase 5 replaces this path) |
| `ccd.data[ccd.mask]` | `BitMaskError`: no conversion without a type (D30) |

### Other findings

- **`array_api_compat.array_namespace` rejects a `BitMask`** with `TypeError`, so array-API
  code does not treat it as an array: `_is_array` is False for it, and `_to_numpy` raises. A
  `BitMask` holds a numpy array (and `flagged` uses numpy's `out=` and `casting="unsafe"`,
  D19), so it cannot move to another namespace or device.
- **`handle_mask=xp.logical_or` is passed explicitly** by `subtract_bias`, `subtract_dark`,
  `flat_correct` and `cosmicray_lacosmic`, and is the default of `ccdproc`'s arithmetic
  wrapper. Phase 5's rule that two masks of the same class combine with `bitwise_or` applies
  only when no `handle_mask` is given, so it never applies through `ccdproc`.
- **The `flags` deprecation reaches `ccdproc`'s tests**, which turn warnings into errors
  (`filterwarnings = ["error", ...]` in `pyproject.toml`):
  - `_calculate_size_of_image` (`combiner.py`, line 1201) reads `ccd.flags` for every
    `combine`, to estimate memory, so every `combine` would warn;
  - `tests/test_wrapped_external_funcs.py` builds `CCDData(..., flags=...)`.
- **`ccdproc.bitfield_to_boolean_mask`** is a public wrapper of astropy's, which Phase 3
  deprecated, and `tests/test_bitfield.py` calls it, so those tests would fail too. `ccdproc`
  would need to deprecate its wrapper as well.

## `specutils`

### Its own mask setter

`Spectrum` is an `NDCube` (from `ndcube`), and overrides its mask setter
(`specutils/spectra/spectrum.py`, line 686) with a shape check that starts with
`np.array(value)`, a conversion with no type. Under D30 that raises, so a `Spectrum` cannot be
built with a `BitMask` at all, and nor can anything built through the constructor.

The `Spectrum` docstring documents integer masks as supported: "values in the flux to be
masked are those that `astype(bool)` converts to True".

### Results

The second column is the `BitMask` as given to the constructor. The third is a `BitMask` placed
in `_mask`, as if the setter kept it. The last two columns are plain masks, for comparison.

| Operation | `BitMask`, via the setter | `BitMask`, if kept | Boolean | Integer (`uint8`) |
|---|---|---|---|---|
| `spec[10:20]`, `extract_region` | `BitMaskError` | `BitMaskError` (rebuilt through the setter) | Works | Works (integer mask) |
| `spec + spec`, `spec * 2` | `BitMaskError` | Boolean | Boolean | Boolean |
| `collapse("mean")` | `BitMaskError` | `BitMaskError`: `mask != 0` (D30) | Works | Works |
| `line_flux`, `equivalent_width`, `centroid`, `gaussian_sigma_width`, `snr`, `fit_lines` | `BitMaskError` | `BitMaskError`: `flux[~mask]` | Works | `IndexError`: index 255 out of bounds |
| `fwhm` | `BitMaskError` | Works (does not use the mask) | Works | Works |
| `excise_regions` | `BitMaskError` | Plain integers (`np.delete`) | Boolean | Integer |
| `noise_region_uncertainty`, `box_smooth` | `BitMaskError` | `BitMaskError` (setter) | Works | Works |
| `snr_threshold` | `BitMaskError` | Boolean (replaces the mask) | Boolean | Boolean |
| `FluxConservingResampler` | `BitMaskError` | No mask (dropped for any mask) | No mask | No mask |
| `SpectrumCollection.from_spectra` | `BitMaskError` | `BitMaskError`: `np.array([...])` | Works | Works |
| Writing `tabular-fits` | `BitMaskError` | `ValueError`: no Table column from a `BitMask` | Works | Works |

### Other findings

- **Integer masks already fail in `specutils`, independently of `bitmask`.** Six analysis and
  fitting functions (and `analysis/flux.py`'s other paths) select good pixels with
  `flux[~spectrum.mask]`. For an integer mask, `~` is a bitwise NOT and the result is used for
  integer indexing: on a `uint8` mask every unflagged pixel becomes index 255, which raised
  `IndexError` here, and a mask whose values happen to be valid indices would select the wrong
  pixels silently. The JWST loader (`io/default_loaders/jwst_reader.py`, line 755) stores the
  raw DQ array as the mask, so its spectra take this path. A `BitMask` turns the case into an
  error; `flux[~mask.flagged()]` is the correct form for it. The bug may be worth reporting
  upstream.
- **The loaders reduce bit arrays to booleans** when they read them: SDSS, SDSS-V, MaNGA,
  DESI and Subaru PFS with `!= 0`; HST/STIS with `(DQ & sdqflags) != 0`, which selects some of
  the bits. These are where `BitMask` classes for survey and instrument flags would be used,
  but they are outside Phase 5.

## `ndcube` (under `specutils`)

`NDCube` itself stores a `BitMask` unchanged.

| Operation | Outcome |
|---|---|
| `NDCube(..., mask=BitMask)`, slicing, `cube * 2`, `squeeze()`, `to_nddata()` | The `BitMask` is kept |
| `cube.rebin((2, 1))` | `AttributeError`: no `reshape` (`ndcube/ndcube.py`, line 1329) |
| `cube + cube` | `TypeError` for any two cubes (not specific to masks) |

## Audit of mask conversions (S1, D57)

Done in Phase 5 (2026-12-18), for the downstream migration guide and the APE. Every source
line of `ccdproc` (`30e926f`) and `specutils` (`733aaf2`) that mentions a mask was read, tests
and docs excluded. The outcomes were run in the scratch environment above, with the current
`bitmask` first on the path and astropy's setter patched to keep a `BitMask`, as Phase 5 does.
Outcomes marked "by reading" were not run. The probe scripts were throwaway and are not kept.
The `astropy/nddata` side is in the implementation log, under Phase 5, step 2.

### `ccdproc`

`_set_mask` converts with a type, `xp.asarray(value, dtype=xp.bool, ...)`, so every path that
wraps, copies (`_copy_ccddata`) or slices (`_slice_ccddata`) an image works, and sees "any
bit set", undeclared bits included. What remains are the functions that read the user's
`ccd.mask` directly, and `CCDData.copy()`, which keeps a `BitMask` under Phase 5:

| Where | Code | Outcome with a `BitMask` |
|---|---|---|
| `core.py`, `ccd_process` | `_is_array(bad_pixel_mask)` | `TypeError` (`array_namespace` rejects it) |
| `core.py`, `wcs_project` | `_to_numpy(ccd.mask)` | `TypeError`; `_warn_host_copy` before it skips the mask silently |
| `core.py`, `cosmicray_lacosmic` | `_to_numpy(mask)` | `TypeError` |
| `core.py`, `sigma_func` | `xp.asarray(mask, device=...)` | `BitMaskError` (no type) |
| `core.py`, `rebin` (deprecated) | `ccd.copy()`, then `rebin(nccd.mask, ...)` | `TypeError`; boolean before Phase 5, when the copy converted |
| `core.py`, `cosmicray_median`; `combiner.py`, `Combiner` | `xp.asarray(mask, dtype=xp.bool, ...)` | Works; any bit set |
| `combiner.py`, `combine` | `_set_mask(ccd, ccd.mask)` | Works; any bit set |

The changes `ccdproc` would need:
- give `sigma_func`'s conversion a type;
- convert with a type before `_is_array`, `_to_numpy` or `_warn_host_copy` sees a mask, in
  `wcs_project` and `cosmicray_lacosmic`;
- accept a `BitMask` for `bad_pixel_mask` in `ccd_process`;
- use `_copy_ccddata` in `rebin`;
- decide whether `_set_mask` keeps a `BitMask`, at least for numpy data. Today it turns
  every mask into "any bit set", not `flagged()`.

### `specutils`

The `Spectrum` mask setter's `np.array(value)` has no type, so it raises `BitMaskError`, and
so does everything that rebuilds a `Spectrum`. `SpectrumCollection` stores any mask
unconverted, so it alone keeps a `BitMask`. The lines below the setter are what a `BitMask`
would meet if the setter kept it:

| Where | Code | Outcome with a `BitMask` |
|---|---|---|
| `spectrum.py`, mask setter | `np.array(value)` | `BitMaskError` |
| `spectrum.py`, `__getitem__`, `with_spectral_axis_unit` and others that rebuild | `mask=self.mask[item]`, then the setter | `BitMaskError` at the setter |
| `spectrum.py`, `collapse` | `np.where(self.mask != 0)` | `BitMaskError` |
| `spectrum.py`, flux arithmetic | `NDDataArray(..., mask=...)`, then `Spectrum(mask=...)` | Boolean today; under Phase 5 the mask stays a `BitMask` and the setter raises (by reading) |
| `analysis/flux.py`, `location.py`, `uncertainty.py`, `width.py` (8 functions) and `fitting/fitmodels.py`, `fit_lines` | `flux[~mask]` | `BitMaskError` at the indexing; `~mask` itself toggles the declared bits |
| `spectrum_collection.py`, `from_spectra` | `np.array([spec.mask ...])` | `BitMaskError` |
| `manipulation/utils.py`, `excise_regions`; `spectrum.py`, `move_spectral_axis` | `np.delete(mask, ...)`, `np.swapaxes(mask, ...)` | Works, but the result is plain integers, an integer mask |
| `io/default_loaders/tabular_fits.py`, `wcs_fits.py` (`wcs1d`); `io/asdf/converters.py` | the mask written as a column, an HDU or an asdf node | `ValueError`, `TypeError` and `ValidationError` respectively |
| `spectrum.py`, `__deepcopy__`; `manipulation.py`, `snr_threshold` | `deepcopy(mask)`; a new mask replaces the old | Works |

The loaders build their own booleans from integer FITS data, and don't touch an `NDData`
mask; `jwst_reader.py` and `wcs_fits.py` pass integer DQ arrays as the mask, which is the
integer-mask bug above.

The changes `specutils` would need:
- in the `Spectrum` setter, keep a `BitMask` or convert with `np.asarray(value, dtype=bool)`,
  and check `SpectrumCollection`'s mask the same way;
- replace `~mask` with `~np.asarray(mask, dtype=bool)` (or `~mask.flagged()`) at the nine
  analysis sites, which also fixes the integer-mask bug;
- replace `mask != 0` in `collapse`, and give `from_spectra`'s `np.array` a type;
- convert, or rewrap as `type(mask)(...)`, after `np.delete` and `np.swapaxes`;
- write `mask.array` with `type(mask).to_header()`, or a boolean, in the three writers.

### The forms, across all three packages

| Form | `astropy/nddata` | `ccdproc` | `specutils` |
|---|---|---|---|
| Conversion without a type | — | 1 | 2 |
| Conversion to `bool` (works; any bit set) | 1, changed to keep the mask | 4 | — |
| `~mask` and indexing with a mask | — | — | 9 sites |
| Comparison with a number | — | — | 1 |
| Missing array method (`astype`, `reshape`) | 2, both changed | — | — |
| Array-API namespace | — | 4 raise | — |
| numpy function returning plain integers | — | — | 2 |
| Writing the mask to a file | 1, changed to write the bits | — | 3 raise |
| `np.ma`, `Masked`, `deepcopy`, slicing, `copy()` | all work | work | work |

## What follows for Phase 5 and the APE

The points this review raises are merged with the implementation log's own in one list,
"Items to settle for Phase 5" in
[`bitmask_to_astropy_implementation.md`](bitmask_to_astropy_implementation.md), where they
are decided:

| Point | Item |
|---|---|
| Packages with their own mask setters (`ccdproc`, `specutils`, `ndcube`), and the `specutils` integer-mask bug | S6 |
| More forms of untyped conversion for the audit (`~mask` as an index, `mask != 0`, `np.array(mask)`, lists of masks, Table columns, `mask.reshape`) | S1 |
| The array API | S3 |
| `handle_mask` given explicitly | S2 |
| What downstream code sees as "masked" | S4 |
| Deprecations under warnings-as-errors | S5 |
