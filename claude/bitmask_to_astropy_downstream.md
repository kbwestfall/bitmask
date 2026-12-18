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

## What follows for Phase 5 and the APE

These are the points to settle, or to state in the APE. They extend the "To settle" list of
the implementation log.

1. **Packages with their own mask setters.** Phase 5 changes the setter of `NDDataArray`, but
   neither package uses it: `ccdproc` has `_set_mask`, which converts to booleans, and
   `Spectrum` has its own setter, which raises. A `BitMask` survives in either only once that
   package changes its setter. `ndcube` already keeps it. The APE should name the three
   packages and what each would change.
2. **More forms of untyped conversion.** "To settle" item 1 names `data[mask]`. These forms
   also raise under D30 and appear downstream: `~mask` used as an index, `mask != 0`,
   `np.array(mask)` in a setter, `np.array` of a list of masks, a Table column, and
   `mask.reshape`. The `astropy/nddata` audit should look for all of them.
3. **The array API.** `ccdproc`'s wrapper is meant as a draft for astropy itself. If astropy's
   mask setter moves to `xp.asarray(..., dtype=xp.bool, device=...)`, it must also decide what
   to do with a `BitMask`, which is numpy-only and not an array to `array_api_compat`. The APE
   should take a position, for example that a `BitMask` mask stays in numpy, on the host,
   whatever the namespace of the data.
4. **`handle_mask` given explicitly.** Code that passes `handle_mask=np.logical_or` (as
   `ccdproc` always does) gets a boolean, whatever Phase 5's default does. Decide with "To
   settle" item 2 whether two masks of the same class combine bitwise under an explicit
   `logical_or` as well, or only under the default.
5. **What downstream code sees as "masked".** Through `ccdproc`, and any code that converts
   with `dtype=bool`, a `BitMask` means "any bit set", undeclared bits included, not
   `flagged()`. This belongs with the open question on undeclared bits (D35), as a fact about
   current behavior.
6. **Deprecations and warnings-as-errors.** The deprecations of `flags` and of
   `bitfield_to_boolean_mask` make `ccdproc`'s test suite fail as soon as they are released,
   since it turns warnings into errors and uses both. The APE should list the affected uses,
   so that they can be changed during the deprecation period.
