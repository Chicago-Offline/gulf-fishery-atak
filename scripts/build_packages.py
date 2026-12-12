#!/usr/bin/env python3
"""
build_packages.py - Build ATAK data packages (.zip) from CSV marker sources.

Usage:
    python3 scripts/build_packages.py [area]     # build specific area
    python3 scripts/build_packages.py            # build all areas

Outputs: build/{area}/{layer}.zip
Each .zip contains:
  - MANIFEST
  - content/{layer}.kml  (CoT XML with usericon tags)
  - content/{overlay}.kml (GeoJSON overlays if present)
"""

import os
import sys
import csv
import json
import uuid
import zipfile
import datetime
from pathlib import Path
from xml.sax.saxutils import escape

SCRIPT_DIR = Path(__file__).parent
BASE_DIR = SCRIPT_DIR.parent
SOURCES_DIR = BASE_DIR / 'sources'
BUILD_DIR = BASE_DIR / 'build'

ICONSET_UID = '34ae1613-9645-4222-a9d2-e5f243dea2865'  # "Default" (ATAK built-in)

# Generated from a real device's ATAK iconsets.sqlite (see sources/_icons/).
# Lets markers.csv name ANY installed iconset -- Default is only 11 groups,
# while OSM/Google add lighthouse, fossil, viewpoint, harbour, forbidden, etc.
ICON_INDEX_PATH = SOURCES_DIR / '_icons' / 'icon_index.json'
try:
    _ICON_INDEX = json.loads(ICON_INDEX_PATH.read_text())
except FileNotFoundError:
    _ICON_INDEX = None

# Required CSV columns ('iconset' is optional, defaults to Default)
REQUIRED_COLUMNS = {'name', 'lat', 'lon', 'layer', 'icon_group', 'icon_file'}


def icon_path(icon_group: str, icon_file: str, iconset: str = 'Default') -> str:
    """Resolve iconset/group/file.png -> '<iconset-uid>/group/file.png'.

    ATAK renders iconsetpath verbatim and an unresolvable path yields a
    featureless default pin with NO error logged anywhere, on device or in
    the build. So the only place a typo can be caught is here. Fail loud.
    """
    iconset = (iconset or 'Default').strip() or 'Default'
    if _ICON_INDEX is None:
        if iconset != 'Default':
            raise SystemExit(
                f'{ICON_INDEX_PATH} missing; cannot resolve iconset {iconset!r}')
        return f'{ICONSET_UID}/{icon_group}/{icon_file}'
    uid = _ICON_INDEX['iconsets'].get(iconset)
    if not uid:
        raise SystemExit(f'unknown iconset {iconset!r}; installed: '
                         + ', '.join(sorted(_ICON_INDEX['iconsets'])))
    have = _ICON_INDEX['icons'].get(iconset, {}).get(icon_group, [])
    if icon_file not in have:
        raise SystemExit(
            f'icon {iconset}/{icon_group}/{icon_file} is not installed.\n'
            f'  group {icon_group!r} contains: '
            + (', '.join(have[:14]) + (' ...' if len(have) > 14 else '')
               if have else '(no such group in this iconset)'))
    return f'{uid}/{icon_group}/{icon_file}'


def make_uid(name: str, area: str) -> str:
    """Generate a stable UID for a marker."""
    ns = uuid.UUID('12345678-1234-5678-1234-567812345678')
    return str(uuid.uuid5(ns, f'{area}:{name}'))


def now_stale() -> str:
    """CoT stale time - 1 year from now."""
    dt = datetime.datetime.utcnow() + datetime.timedelta(days=365)
    return dt.strftime('%Y-%m-%dT%H:%M:%S.000Z')


def now_time() -> str:
    dt = datetime.datetime.utcnow()
    return dt.strftime('%Y-%m-%dT%H:%M:%S.000Z')


ICON_PNG_DIR = SOURCES_DIR / '_icons' / 'png'

# On-device iconset bitmap database (stock ATAK path; bitmaps for ALL
# installed iconsets -- Default, OSM, Google -- live in this one file).
ICONS_DB = '/storage/emulated/0/atak/Databases/iconsets.sqlite'

# Icons referenced by a package whose PNG was never extracted locally.
# Cosmetic only (ATAK renders from the sqlite:// href); reported at build end.
_MISSING_PNGS = set()


def sqlite_href(iconsetpath: str) -> str:
    """Portable <Icon><href> URI for an installed-iconset bitmap.

    🔴 ATAK's GLBitmapLoader resolves icon hrefs ONLY through registered URI
    scheme handlers (asset:// base64:// file:// resource:// sqlite://
    http(s):// zip://). A bare relative path like 'icons/foo.png' carries no
    scheme, so no handler claims it and the marker silently draws as a plain
    white dot -- no matter which PNGs the zip bundles. Verified on-device
    2026-11-08 (pnw-trip v9; v2-v8 bundled-PNG layouts all failed as dots).

    Key the query on iconset_uid + groupName + filename -- portable across
    devices with the iconset installed. NEVER key on rowid (device-local).
    iconsetpath is icon_path() output: '<iconset-uid>/<group>/<file>.png'.
    """
    uid, group, filename = iconsetpath.split('/', 2)
    q = ("select bitmap from icons where iconset_uid='%s' "
         "and groupName='%s' and filename='%s'" % (uid, group, filename))
    return 'sqlite://%s?query=%s' % (ICONS_DB, q)


def icon_asset(iconset: str, group: str, filename: str):
    """Return (zip_entry, source_path) for an icon PNG shipped in the package.

    ⚠️ Bundled PNGs are shipped for self-consistency / non-ATAK tooling only.
    ATAK does NOT render them for overlay-loaded KML -- the <href> must carry
    a loadable URI scheme (see sqlite_href above). The old claim here that a
    relative PNG path inside the zip was the only thing that works was the
    2026-11-05 misdiagnosis: the known-good packages rendered via sqlite://
    URIs ATAK had written for hand-picked icons, not via their bundled PNGs.
    Retracted 2026-11-08.
    """
    iconset = (iconset or 'Default').strip() or 'Default'
    src = ICON_PNG_DIR / iconset / group / filename
    if not src.exists():
        # Best-effort since 2026-11-08: ATAK renders from the sqlite:// href,
        # never from these bundled bytes, so a missing extraction is cosmetic.
        # Correctness of the icon reference is still enforced loudly by
        # icon_path() against icon_index.json -- a typo'd icon name dies there.
        _MISSING_PNGS.add(f'{iconset}/{group}/{filename}')
        return None, None
    return f'icons/{iconset}_{group}_{filename}', src


def build_cot_kml(markers: list, layer: str, area: str):
    """Build a KML of markers for ATAK. Returns (kml_text, {zip_entry: path})."""
    assets = {}
    lines = [
        '<?xml version="1.0" encoding="utf-8" standalone="yes"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2"',
        '     xmlns:gx="http://www.google.com/kml/ext/2.2"',
        '     xmlns:atom="http://www.w3.org/2005/Atom">',
        '<Document>',
        f'  <name>{escape(layer)}</name>',
        f'  <visibility>1</visibility>',
        f'  <open>1</open>',
    ]

    for m in markers:
        uid = make_uid(m['name'], area)
        cot_type = m.get('cot_type', 'a-f-G-U-C')
        icon_p = icon_path(m['icon_group'], m['icon_file'],
                           m.get('iconset', 'Default'))
        entry, src = icon_asset(m.get('iconset', 'Default'),
                                m['icon_group'], m['icon_file'])
        if entry:
            assets[entry] = src
        # KML IconStyle <color> MULTIPLIES the icon bitmap, so anything other
        # than ffffffff tints the artwork and destroys a multi-colour icon.
        # Known-good packages all use ffffffff. Category colour now lives in
        # the icon choice itself, not a tint.
        color = 'ffffffff'
        remarks = m.get('remarks', '')

        lines.append(f'  <Placemark>')
        lines.append(f'    <name>{escape(m["name"])}</name>')
        lines.append(f'    <visibility>1</visibility>')
        if remarks:
            lines.append(f'    <description>{escape(remarks)}</description>')
        lines.append(f'    <styleUrl>#style_{uid[:8]}</styleUrl>')
        lines.append(f'    <Style id="style_{uid[:8]}">')
        lines.append(f'      <IconStyle>')
        lines.append(f'        <color>{color}</color>')
        lines.append(f'        <scale>1.0</scale>')
        lines.append(f'        <Icon>')
        lines.append(f'          <href>{escape(sqlite_href(icon_p))}</href>')
        lines.append(f'        </Icon>')
        lines.append(f'      </IconStyle>')
        lines.append(f'    </Style>')
        lines.append(f'    <ExtendedData>')
        lines.append(f'      <Data name="uid"><value>{uid}</value></Data>')
        lines.append(f'      <Data name="type"><value>{cot_type}</value></Data>')
        lines.append(f'      <Data name="how"><value>h-g-i-g-o</value></Data>')
        lines.append(f'      <Data name="time"><value>{now_time()}</value></Data>')
        lines.append(f'      <Data name="stale"><value>{now_stale()}</value></Data>')
        lines.append(f'      <Data name="callsign"><value>{escape(m["name"])}</value></Data>')
        lines.append(f'      <Data name="iconsetpath"><value>{escape(icon_p)}</value></Data>')
        lines.append(f'    </ExtendedData>')
        lines.append(f'    <Point>')
        lines.append(f'      <coordinates>{m["lon"]},{m["lat"]},0</coordinates>')
        lines.append(f'    </Point>')
        lines.append(f'  </Placemark>')

    lines.append('</Document>')
    lines.append('</kml>')
    return '\n'.join(lines), assets


# ── GeoJSON overlay styling ────────────────────────────────────────────────
#
# Overlays carry optional simplestyle-spec keys so a source file can control
# how ATAK draws it, instead of everything inheriting one hardcoded colour.
# Keys may sit on each feature's "properties" or in a top-level "atak" block
# on the FeatureCollection (feature wins over collection wins over default).
#
#   stroke          "#rrggbb" line colour
#   stroke-width    line width in px
#   stroke-opacity  0.0 - 1.0
#   fill            "#rrggbb", or false for an outline-only polygon
#   fill-opacity    0.0 - 1.0  (0 is also outline-only)
#
# The defaults below reproduce the pre-styling output byte-for-byte, so
# existing overlays (hydro, parcels, roads) render exactly as they did.
LINE_STYLE_DEFAULT = {'stroke': '#ff5500', 'stroke-width': 2, 'stroke-opacity': 1.0}
POLY_STYLE_DEFAULT = {'stroke': '#ffaa00', 'stroke-width': 1, 'stroke-opacity': 1.0,
                      'fill': '#ffaa00', 'fill-opacity': 0.2}
POINT_STYLE_DEFAULT = {'stroke': '#ffaa00', 'stroke-opacity': 1.0, 'scale': 1.0}


def kml_color(hex_rgb: str, opacity: float = 1.0) -> str:
    """#rrggbb (+ 0-1 opacity) -> KML aabbggrr."""
    h = str(hex_rgb).lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    if len(h) != 6:
        h = 'ffaa00'
    r, g, b = h[0:2], h[2:4], h[4:6]
    a = max(0, min(255, int(round(float(opacity) * 255))))
    return f'{a:02x}{b}{g}{r}'.lower()


def resolve_style(props: dict, collection_style: dict, defaults: dict) -> dict:
    """Merge default <- collection "atak" block <- per-feature properties."""
    style = dict(defaults)
    for src in (collection_style or {}, props or {}):
        for key in ('stroke', 'stroke-width', 'stroke-opacity',
                    'fill', 'fill-opacity', 'scale'):
            if key in src and src[key] is not None:
                style[key] = src[key]
    return style


def line_style_xml(style: dict) -> str:
    color = kml_color(style.get('stroke', '#ffaa00'), style.get('stroke-opacity', 1.0))
    width = style.get('stroke-width', 1)
    width = int(width) if float(width) == int(float(width)) else width
    return f'<LineStyle><color>{color}</color><width>{width}</width></LineStyle>'


def poly_style_xml(style: dict) -> str:
    """PolyStyle for a polygon; outline-only when fill is false/0 opacity.

    Belt and braces for ATAK: a <fill>0</fill> flag AND a fully transparent
    fill colour. Some ATAK/KML importers honour only one of the two, and an
    accidentally filled boundary washes out the imagery underneath it.
    """
    fill = style.get('fill', '#ffaa00')
    fill_opacity = float(style.get('fill-opacity', 0.2))
    if fill is False or fill is None or fill_opacity <= 0:
        return '<PolyStyle><color>00ffffff</color><fill>0</fill><outline>1</outline></PolyStyle>'
    return (f'<PolyStyle><color>{kml_color(fill, fill_opacity)}</color>'
            f'<fill>1</fill><outline>1</outline></PolyStyle>')


def description_xml(props: dict) -> str:
    """CDATA description from a feature's non-styling properties."""
    skip = {'name', 'stroke', 'stroke-width', 'stroke-opacity',
            'fill', 'fill-opacity', 'scale'}
    rows = [(k, v) for k, v in (props or {}).items()
            if k not in skip and v not in (None, '')]
    if not rows:
        return ''
    body = '<br/>'.join(f'<b>{escape(str(k))}:</b> {escape(str(v))}' for k, v in rows)
    return f'    <description><![CDATA[{body}]]></description>'


def geojson_to_kml(geojson_path: Path, name: str) -> str:
    """Convert a GeoJSON file to a KML overlay for ATAK."""
    with open(geojson_path) as f:
        gj = json.load(f)

    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2">',
        '<Document>',
        f'  <name>{escape(name)}</name>',
    ]

    features = gj.get('features', []) if gj.get('type') == 'FeatureCollection' else [gj]
    collection_style = gj.get('atak', {}) if isinstance(gj, dict) else {}

    def placemark(feat_name, props, style_xml, geometry_xml):
        lines.append(f'  <Placemark>')
        lines.append(f'    <name>{escape(str(feat_name))}</name>')
        desc = description_xml(props)
        if desc:
            lines.append(desc)
        lines.append(f'    <Style>{style_xml}</Style>')
        lines.append(f'    {geometry_xml}')
        lines.append(f'  </Placemark>')

    def coord_str(coords):
        """Serialise a coordinate list, preserving source elevation.

        This used to hardcode ',0'. GeoJSON positions may carry a third
        element, and flattening it to zero silently destroyed survey
        elevations on the way into the package. Z is kept as given; we do
        NOT emit <altitudeMode>absolute>, so rendering still clamps to
        ground - the point is to stop discarding the data, not to make
        markers float.
        """
        return ' '.join(
            f'{c[0]},{c[1]},{c[2] if len(c) > 2 else 0}' for c in coords)

    def polygon_xml(rings):
        """Polygon with holes.

        rings[0] is the outer boundary, rings[1:] are interior rings. This
        used to render rings[0] only, so a pond with an island, or any
        donut parcel, came out solid - the hole silently filled in. On a
        map that reads as 'you can walk there' about ground you cannot.
        """
        def ring(r):
            return f'<LinearRing><coordinates>{coord_str(r)}</coordinates></LinearRing>'
        xml = ['<Polygon><outerBoundaryIs>', ring(rings[0]), '</outerBoundaryIs>']
        for hole in rings[1:]:
            xml += ['<innerBoundaryIs>', ring(hole), '</innerBoundaryIs>']
        xml.append('</Polygon>')
        return ''.join(xml)

    for feat in features:
        geom = feat.get('geometry', {}) or {}
        props = feat.get('properties', {}) or {}
        # 'title' is the Canonical Point Schema (CPS v1) name property and must
        # be checked first. Without it every CPS feature missed all three keys
        # and fell through to the file-stem fallback, so an entire overlay
        # imported as N identically-named placemarks - unusable on device and
        # not obviously a bug, because the package still built cleanly.
        feat_name = (props.get('title') or props.get('name')
                     or props.get('GNIS_NAME') or props.get('FULLNAME') or name)
        gtype = geom.get('type')

        if gtype in ('LineString', 'MultiLineString'):
            style = resolve_style(props, collection_style, LINE_STYLE_DEFAULT)
            style_xml = line_style_xml(style)
            parts = [geom['coordinates']] if gtype == 'LineString' else geom['coordinates']
            for coords in parts:
                placemark(feat_name, props, style_xml,
                          f'<LineString><coordinates>{coord_str(coords)}</coordinates></LineString>')

        elif gtype in ('Polygon', 'MultiPolygon'):
            style = resolve_style(props, collection_style, POLY_STYLE_DEFAULT)
            style_xml = line_style_xml(style) + poly_style_xml(style)
            polys = [geom['coordinates']] if gtype == 'Polygon' else geom['coordinates']
            for poly in polys:
                placemark(feat_name, props, style_xml, polygon_xml(poly))

        elif gtype in ('Point', 'MultiPoint'):
            style = resolve_style(props, collection_style, POINT_STYLE_DEFAULT)
            color = kml_color(style.get('stroke', '#ffaa00'), style.get('stroke-opacity', 1.0))
            style_xml = f'<IconStyle><color>{color}</color><scale>{style.get("scale", 1.0)}</scale></IconStyle>'
            pts = [geom['coordinates']] if gtype == 'Point' else geom['coordinates']
            for c in pts:
                placemark(feat_name, props, style_xml,
                          f'<Point><coordinates>{coord_str([c])}</coordinates></Point>')

    lines.append('</Document>')
    lines.append('</kml>')
    return '\n'.join(lines)


def make_package_uid(name: str) -> str:
    """Stable UID for a data package, derived from its name.

    Why this is uuid5 and not uuid4 (2026-11-12)
    --------------------------------------------
    ATAK keys Package Manager entries on the MANIFEST uid. This used to be
    uuid.uuid4(), so every rebuild of the same package announced itself as a
    brand new package: three distinct PNW-Road-Trip entries landed on
    m2uehlair in a single afternoon, and because we also set
    onReceiveDelete=false, none of them retract. The user had to delete stale
    entries by hand after every push.

    Deriving the uid from the package name makes a rebuild an *update* of the
    same entry instead of a fourth copy. Markers already did this via
    make_uid(); the manifest was simply missed.

    Note: the first build after this change still produces one final new
    entry, because the uid necessarily differs from the old random ones.
    Clear the stale entries once; after that it is stable.
    """
    ns = uuid.UUID('12345678-1234-5678-1234-567812345678')
    return str(uuid.uuid5(ns, f'package:{name}'))


def build_manifest(name: str, files: list) -> str:
    """Build a MANIFEST file for the data package."""
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<MissionPackageManifest version="2">',
        '  <Configuration>',
        f'    <Parameter name="uid" value="{make_package_uid(name)}"/>',
        f'    <Parameter name="name" value="{escape(name)}"/>',
        f'    <Parameter name="onReceiveDelete" value="false"/>',
        '  </Configuration>',
        '  <Contents>',
    ]
    for filepath in files:
        lines.append(f'    <Content ignore="false" zipEntry="{filepath}"/>')
    lines.append('  </Contents>')
    lines.append('</MissionPackageManifest>')
    return '\n'.join(lines)


ACRONYMS = {'pnw', 'atak', 'tak', 'usgs', 'gmrs', 'dmr', 'poi', 'pois',
            'rv', 'us', 'kml', 'ots', 'grg', 'sar'}


def pretty_name(area: str, label: str) -> str:
    """Human-readable package name for the MANIFEST 'name' parameter.

    ATAK's Data Packages list renders this string and nothing else, so it is
    the only place the on-device label is set. Keep the zip FILENAME
    machine-safe (ASCII, underscores) and put the readable form here.
    """
    words = area.replace('-', ' ').replace('_', ' ').split()
    pretty_area = ' '.join(w.upper() if w.lower() in ACRONYMS else w.capitalize()
                           for w in words)
    label = label.replace('_', ' ').strip()
    return f'{pretty_area} - {label}'.strip(' -')


def build_combined_kml(layers: dict, area: str):
    """One KML, one <Folder> per layer. Returns (kml_text, {zip_entry: path}).

    ATAK's Overlay Manager renders a KML's <Folder> hierarchy as an expandable
    tree with a visibility checkbox per node, so a single package can still be
    toggled layer-by-layer on device. Separate per-layer packages are NOT
    required for that -- they only clutter the Data Packages list.
    """
    assets = {}
    lines = [
        '<?xml version="1.0" encoding="utf-8" standalone="yes"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2"',
        '     xmlns:gx="http://www.google.com/kml/ext/2.2"',
        '     xmlns:atom="http://www.w3.org/2005/Atom">',
        '<Document>',
        f'  <name>{escape(pretty_name(area, ""))}</name>',
        '  <visibility>1</visibility>',
        '  <open>1</open>',
    ]

    for layer in sorted(layers):
        lines.append('  <Folder>')
        lines.append(f'    <name>{escape(layer)}</name>')
        lines.append('    <visibility>1</visibility>')
        lines.append('    <open>0</open>')
        for m in layers[layer]:
            uid = make_uid(m['name'], area)
            cot_type = m.get('cot_type', 'a-f-G-U-C')
            iconset = m.get('iconset', 'Default')
            icon_p = icon_path(m['icon_group'], m['icon_file'], iconset)
            entry, src = icon_asset(iconset, m['icon_group'], m['icon_file'])
            if entry:
                assets[entry] = src
            remarks = m.get('remarks', '')
            lines.append('    <Placemark>')
            lines.append(f'      <name>{escape(m["name"])}</name>')
            lines.append('      <visibility>1</visibility>')
            if remarks:
                lines.append(f'      <description>{escape(remarks)}</description>')
            lines.append(f'      <styleUrl>#style_{uid[:8]}</styleUrl>')
            lines.append(f'      <Style id="style_{uid[:8]}">')
            lines.append('        <IconStyle>')
            # <color> MULTIPLIES the bitmap -- ffffffff is the only safe value.
            lines.append('          <color>ffffffff</color>')
            lines.append('          <scale>1.0</scale>')
            lines.append(f'          <Icon><href>{escape(sqlite_href(icon_p))}</href></Icon>')
            lines.append('        </IconStyle>')
            lines.append('      </Style>')
            lines.append('      <ExtendedData>')
            lines.append(f'        <Data name="uid"><value>{uid}</value></Data>')
            lines.append(f'        <Data name="type"><value>{cot_type}</value></Data>')
            lines.append('        <Data name="how"><value>h-g-i-g-o</value></Data>')
            lines.append(f'        <Data name="time"><value>{now_time()}</value></Data>')
            lines.append(f'        <Data name="stale"><value>{now_stale()}</value></Data>')
            lines.append(f'        <Data name="callsign"><value>{escape(m["name"])}</value></Data>')
            lines.append(f'        <Data name="iconsetpath"><value>{escape(icon_p)}</value></Data>')
            lines.append('      </ExtendedData>')
            lines.append(f'      <Point><coordinates>{m["lon"]},{m["lat"]},0</coordinates></Point>')
            lines.append('    </Placemark>')
        lines.append('  </Folder>')

    lines.append('</Document>')
    lines.append('</kml>')
    return '\n'.join(lines), assets


def build_area_combined(area: str):
    """Build ONE package for the whole area: folders instead of separate zips."""
    area_dir = SOURCES_DIR / area
    markers_csv = area_dir / 'markers.csv'
    if not markers_csv.exists():
        print(f"  No markers.csv for {area}, skipping")
        return None

    out_dir = BUILD_DIR / area
    out_dir.mkdir(parents=True, exist_ok=True)

    with open(markers_csv, newline='', encoding='utf-8') as f:
        all_markers = list(csv.DictReader(f))
    if not all_markers:
        print(f"  No markers in {area}, skipping")
        return None

    layers = {}
    for m in all_markers:
        layers.setdefault(m.get('layer', 'General'), []).append(m)

    kml_content, icon_assets = build_combined_kml(layers, area)

    # GeoJSON overlays (hydro, parcels, ...) as sibling <Folder>s in the SAME
    # KML. build_area() ships these as separate overlay zips; combined mode
    # used to drop them entirely, which silently published a markers-only
    # package. Reuses geojson_to_kml() verbatim and re-wraps its <Document>
    # body as a <Folder> so the geometry styling stays identical.
    gj_folders = []
    for gj_file in sorted(area_dir.glob('*.geojson')):
        try:
            # Folder title: a geojson may declare its own display name in a
            # top-level "properties.folder_name". Without this the title is
            # derived from the filename, which cannot express spaces,
            # parentheses or dates -- so a hand-titled folder in a shipped
            # package was NOT reproducible from source and a clean rebuild
            # silently renamed it. Filename stem stays the fallback.
            folder_title = None
            try:
                with open(gj_file, encoding='utf-8') as _gf:
                    _props = json.load(_gf).get('properties') or {}
                cand = _props.get('folder_name')
                if isinstance(cand, str) and cand.strip():
                    folder_title = cand.strip()
            except Exception as _e:
                print(f"    ! could not read folder_name from {gj_file.name}: {_e}")
            if folder_title is None:
                folder_title = gj_file.stem.replace("_", " ").title()

            doc = geojson_to_kml(gj_file, gj_file.stem)
            inner = doc.split('<Document>', 1)[1].rsplit('</Document>', 1)[0]
            inner_lines = inner.splitlines()
            # Drop ONLY the document-level <name>; the Folder supplies its own.
            # Must not filter every <name> line -- those are Placemark names.
            for i, ln in enumerate(inner_lines):
                if ln.strip().startswith('<name>'):
                    del inner_lines[i]
                    break
            inner_lines = [ln for ln in inner_lines if ln.strip()]
            gj_folders.extend(
                ['  <Folder>',
                 f'    <name>{escape(folder_title)}</name>',
                 '    <visibility>1</visibility>',
                 '    <open>0</open>']
                + inner_lines
                + ['  </Folder>'])
            print(f"    + geojson folder: {gj_file.stem} -> {folder_title!r}")
        except Exception as e:
            print(f"    ! geojson folder FAILED {gj_file.name}: {e}")
            raise

    if gj_folders:
        kml_content = kml_content.replace(
            '</Document>', '\n'.join(gj_folders) + '\n</Document>', 1)

    # Document attachments: anything in sources/<area>/attachments/ rides along
    # in the package and IS listed in <Contents>, so ATAK extracts it to the
    # package folder instead of silently ignoring it. Unlike the icon PNGs
    # below, these are meant to be opened by the user (PDFs hand off to the
    # Android document viewer), so they must be declared.
    attach_dir = area_dir / 'attachments'
    attachments = {}
    if attach_dir.is_dir():
        for src in sorted(attach_dir.iterdir()):
            if src.is_file() and not src.name.startswith('.'):
                attachments[f'content/{src.name}'] = src

    safe_area = area.replace(' ', '_').replace('/', '_')
    kml_filename = f'content/{safe_area}.kml'
    zip_path = out_dir / f'{safe_area}_ALL.zip'
    manifest = build_manifest(pretty_name(area, ''),
                              [kml_filename] + sorted(attachments))

    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('MANIFEST/manifest.xml', manifest)
        zf.writestr(kml_filename, kml_content)
        for entry, src in sorted(icon_assets.items()):
            zf.writestr(entry, src.read_bytes())
        for entry, src in sorted(attachments.items()):
            zf.writestr(entry, src.read_bytes())

    for entry in sorted(attachments):
        print(f"    + attachment: {entry}")
    print(f"    OK {zip_path.name} ({len(all_markers)} markers, "
          f"{len(layers)} marker folders, {len(icon_assets)} icons, "
          f"{len(list(area_dir.glob('*.geojson')))} geojson folders, "
          f"{len(attachments)} attachments)")
    return zip_path


def build_area(area: str):
    area_dir = SOURCES_DIR / area
    markers_csv = area_dir / 'markers.csv'

    if not markers_csv.exists():
        print(f"  No markers.csv for {area}, skipping")
        return

    out_dir = BUILD_DIR / area
    out_dir.mkdir(parents=True, exist_ok=True)

    # Read markers
    with open(markers_csv, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        all_markers = list(reader)

    if not all_markers:
        print(f"  No markers in {area}, skipping")
        return

    # Group by layer
    layers = {}
    for m in all_markers:
        layer = m.get('layer', 'General')
        layers.setdefault(layer, []).append(m)

    print(f"  {area}: {len(all_markers)} markers across {len(layers)} layers: {list(layers.keys())}")

    # Build per-layer packages
    for layer, markers in layers.items():
        safe_layer = layer.replace(' ', '_').replace('/', '_').replace('&', 'and')
        pkg_name = f'{area}_{safe_layer}'
        zip_path = out_dir / f'{pkg_name}.zip'

        kml_content, icon_assets = build_cot_kml(markers, layer, area)
        kml_filename = f'content/{safe_layer}.kml'

        content_files = [kml_filename]
        manifest = build_manifest(pretty_name(area, layer), content_files)

        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            # TAK spec: the manifest MUST be at MANIFEST/manifest.xml.
            # A bare entry named 'MANIFEST' still imports (ATAK falls back to
            # scanning content/) but the name parameter is never read, so the
            # package shows up on-device as its raw sha256. Verified 2026-11-05.
            zf.writestr('MANIFEST/manifest.xml', manifest)
            zf.writestr(kml_filename, kml_content)
            # Icon PNGs are NOT listed in <Contents> -- known-good packages
            # ship them as plain zip entries referenced only by the KML href.
            for entry, src in sorted(icon_assets.items()):
                zf.writestr(entry, src.read_bytes())

        print(f"    ✓ {zip_path.name} ({len(markers)} markers)")

    # Build overlay packages for GeoJSON files
    for geojson_file in area_dir.glob('*.geojson'):
        overlay_name = geojson_file.stem
        pkg_name = f'{area}_{overlay_name}_overlay'
        zip_path = out_dir / f'{pkg_name}.zip'

        try:
            kml_content = geojson_to_kml(geojson_file, overlay_name)
            kml_filename = f'content/{overlay_name}.kml'

            content_files = [kml_filename]
            manifest = build_manifest(
                pretty_name(area, f'{overlay_name} overlay'), content_files)

            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                # TAK spec: manifest MUST be at MANIFEST/manifest.xml
                zf.writestr('MANIFEST/manifest.xml', manifest)
                zf.writestr(kml_filename, kml_content)

            print(f"    ✓ {zip_path.name} (GeoJSON overlay)")
        except Exception as e:
            print(f"    ✗ Failed to build overlay {overlay_name}: {e}")


def main():
    args = sys.argv[1:]
    combined = '--combined' in args
    args = [a for a in args if a != '--combined']

    if args:
        areas = args
    else:
        areas = [d.name for d in SOURCES_DIR.iterdir()
                 if d.is_dir() and not d.name.startswith('.') and d.name != 'tiles']

    print(f"Building packages for areas: {areas}")
    BUILD_DIR.mkdir(parents=True, exist_ok=True)

    for area in areas:
        area_dir = SOURCES_DIR / area
        if not area_dir.exists():
            print(f"  Area not found: {area}")
            continue
        print(f"\nBuilding {area}...")
        if combined:
            build_area_combined(area)
        else:
            build_area(area)

    if _MISSING_PNGS:
        print(f"\n  note: {len(_MISSING_PNGS)} icon PNG(s) not extracted locally, "
              f"so not bundled (cosmetic -- ATAK renders from the sqlite:// href):")
        for p in sorted(_MISSING_PNGS):
            print(f"    {p}")
        print("  run scripts/extract_icons.py with a device attached to bundle them.")

    print(f"\nDone. Output in {BUILD_DIR}/")


if __name__ == '__main__':
    main()
