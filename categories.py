"""File classification by extension.

Category keys are internal identifiers (stored in the scan database); the display names live in i18n.py."""

import i18n

CATEGORIES = {
    "video": "mp4 mkv avi mov wmv flv webm m4v mpg mpeg m2ts mts vob 3gp",
    "audio": "mp3 wav flac ogg m4a aac wma aif aiff opus mid midi als alp syx nki ncw",
    "imagem": "jpg jpeg png gif bmp tif tiff webp psd heic raw cr2 nef arw exr tga dds svg ico clip kra xcf hdr",
    "documento": "pdf doc docx xls xlsx xlsb xlsm ppt pptx odt ods odp txt md rtf csv epub accdb mxl musicxml gp gpx gp5",
    "compactado": "zip rar 7z tar gz bz2 xz tgz zst lz4 cab",
    "instalador": "exe msi iso img dmg appx msix msixbundle apk",
    "codigo": ("py pyw ipynb js mjs cjs ts tsx jsx vue svelte cs csproj sln slnx cpp cc c h hpp java kt go rs rb php "
               "html htm css scss json jsonc yml yaml toml ini cfg sh ps1 psm1 bat cmd lua hks gd tscn tres "
               "shader fx glsl hlsl compute sql xml gradle"),
    "modelo3d": "fbx obj glb gltf blend blend1 stl 3mf max ma mb dae usd usda usdz gcode ply abc",
    "modelo_ia": "safetensors ckpt pt pth gguf ggml onnx npz npy pkl h5 tflite engine",
    "jogo": ("pak dcx bnd anibnd chrbnd partsbnd tpf ffxbnd hkx flver vpk uasset umap uexp ubulk utoc ucas assets "
             "resource resS bundle bdt bhd tmod xnb sav esp esm ba2 bsa"),
    "sistema": "dll sys mui cat drv ocx manifest pdb lib a so dylib node",
    "temporario": "tmp temp bak old dmp mdmp etl cache crdownload part partial",
    "log": "log",
}

_BY_EXT = {}
for _cat, _exts in CATEGORIES.items():
    for _e in _exts.split():
        _BY_EXT[_e.lower()] = _cat

# How much each category shrinks in a compressed package (final size / original size).
# Categories with ratio 1.0 are just stored (already compressed, or not worth the time).
COMPRESSION_RATIO = {
    "video": 1.0, "audio": 1.0, "imagem": 1.0, "compactado": 1.0, "modelo_ia": 1.0, "instalador": 1.0,
    "jogo": 1.0, "outros": 1.0,
    "documento": 0.6, "codigo": 0.25, "modelo3d": 0.6, "sistema": 0.5, "temporario": 0.5, "log": 0.15,
}


def label(category, lang=None):
    key = "cat." + category
    return i18n.t(key, lang) if i18n.has(key) else category


def category_of(ext, name=""):
    if not ext:
        return "outros"
    return _BY_EXT.get(ext, "outros")
