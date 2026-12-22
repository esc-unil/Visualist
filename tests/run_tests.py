# -*- coding: utf-8 -*-
"""
Banc d'essai du plugin Visualist, sans interface graphique.

Usage (Windows, installeur OSGeo4W) :
    "C:\\Program Files\\QGIS 3.44.16\\bin\\python-qgis-ltr.bat" tests\\run_tests.py [dossier_du_plugin]
    "C:\\Program Files\\QGIS 4.4.0\\bin\\python-qgis.bat"       tests\\run_tests.py [dossier_du_plugin]

Le jeu de donnees est invente, petit, et construit ici meme (EPSG:2056).
Chaque essai annonce ce qu'il attend, puis compare a ce qu'il mesure.
Le profil QGIS utilise est temporaire : les reglages de l'utilisateur ne sont pas touches.
"""

import importlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import traceback

PLUGIN_DIR = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix='visualist_tests_')
PROFILE = os.path.join(WORK, 'profile')
os.makedirs(PROFILE)

from qgis.core import (Qgis, QgsApplication, QgsFeature, QgsFeatureRequest, QgsGeometry, QgsPointXY,
                       QgsProcessingContext, QgsProcessingFeedback, QgsProcessingUtils,
                       QgsProject, QgsVectorLayer, QgsRectangle)

QGIS_APP = QgsApplication([], False, PROFILE)
QGIS_APP.initQgis()

sys.path.insert(0, os.path.join(QgsApplication.pkgDataPath(), 'python', 'plugins'))
import processing  # noqa: E402
from processing.core.Processing import Processing  # noqa: E402
Processing.initialize()
if QgsApplication.processingRegistry().providerById('native') is None:
    from qgis.analysis import QgsNativeAlgorithms
    QgsApplication.processingRegistry().addProvider(QgsNativeAlgorithms())

X0, Y0 = 2538000.0, 1152000.0
RESULTS = []


class Feedback(QgsProcessingFeedback):
    def __init__(self):
        super().__init__()
        self.messages = []

    def pushInfo(self, info):
        self.messages.append(('info', info))

    def pushWarning(self, warning):
        self.messages.append(('warning', warning))

    def reportError(self, error, fatalError=False):
        self.messages.append(('error', error))

    def pushDebugInfo(self, info):
        self.messages.append(('debug', info))

    def pushCommandInfo(self, info):
        self.messages.append(('command', info))

    def text(self):
        return '\n'.join('{}: {}'.format(k, m) for k, m in self.messages)


def record(name, ok, detail):
    RESULTS.append({'test': name, 'ok': bool(ok), 'detail': detail})
    print('[{}] {} :: {}'.format('OK ' if ok else 'ECHEC', name, detail), flush=True)


# ---------------------------------------------------------------- donnees inventees
POINTS = []  # (dx, dy, grp, ordr, dt, road)
POINTS.append((10, 10, 'A', 1, '2026-01-01 10:00:00', 'Avenue de la Gare'))
for i in range(1, 12):
    POINTS.append((10 + 5 * i, 10 + 4 * i, None, None, None, 'Avenue de la Gare'))
POINTS.append((260, 250, 'A', 2, '2026-01-01 11:00:00', 'Rue du Lac'))
POINTS.append((260, 250, 'B', 1, '2026-01-02 09:00:00', 'Rue du Lac'))
POINTS.append((260, 250, 'B', 2, '2026-01-02 09:30:00', 'Rue du Lac'))
POINTS.append((150, 450, None, None, None, None))
POINTS.append((450, 150, 'A', 3, '2026-01-01 12:00:00', 'Rue du Lac'))
POINTS.append((420, 480, 'B', 3, '2026-01-02 10:00:00', 'Avenue de la Gare'))
POINTS.append((330, 490, None, None, None, None))
N_POINTS = len(POINTS)  # 19


def make_points(multi=False):
    geom_type = 'MultiPoint' if multi else 'Point'
    lyr = QgsVectorLayer(geom_type + '?crs=EPSG:2056&field=grp:string(10)&field=ordr:integer'
                         '&field=dt:string(30)&field=road:string(50)', 'points', 'memory')
    feats = []
    for dx, dy, grp, ordr, dt, road in POINTS:
        f = QgsFeature(lyr.fields())
        f.setAttributes([grp, ordr, dt, road])
        wkt = 'MultiPoint(({} {}))' if multi else 'Point({} {})'
        f.setGeometry(QgsGeometry.fromWkt(wkt.format(X0 + dx, Y0 + dy)))
        feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    lyr.updateExtents()
    return lyr


def make_polygons():
    lyr = QgsVectorLayer('Polygon?crs=EPSG:2056&field=pid:integer&field=pop:integer&field=val:double',
                         'polygons', 'memory')
    feats = []
    for row in range(5):
        for col in range(5):
            f = QgsFeature(lyr.fields())
            val = 10.0 + col + row if (col < 2 and row < 2) else 1.0 + 0.1 * ((col * 3 + row) % 4)
            f.setAttributes([row * 5 + col, 7 + row * 5 + col, val])
            f.setGeometry(QgsGeometry.fromRect(QgsRectangle(X0 + col * 100, Y0 + row * 100,
                                                            X0 + (col + 1) * 100, Y0 + (row + 1) * 100)))
            feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    lyr.updateExtents()
    return lyr


def make_lines():
    lyr = QgsVectorLayer('LineString?crs=EPSG:2056&field=lid:integer&field=name:string(50)', 'lines', 'memory')
    f1 = QgsFeature(lyr.fields())
    f1.setAttributes([1, 'Rue du Lac'])
    f1.setGeometry(QgsGeometry.fromWkt('LineString({} {}, {} {})'.format(X0, Y0 + 250, X0 + 500, Y0 + 250)))
    f2 = QgsFeature(lyr.fields())
    f2.setAttributes([2, 'Avenue de la Gare'])
    f2.setGeometry(QgsGeometry.fromWkt('LineString({} {}, {} {})'.format(X0, Y0, X0 + 500, Y0 + 500)))
    lyr.dataProvider().addFeatures([f1, f2])
    lyr.updateExtents()
    return lyr


def point_in_rect(dx, dy, rect):
    return rect.xMinimum() <= X0 + dx <= rect.xMaximum() and rect.yMinimum() <= Y0 + dy <= rect.yMaximum()


# ---------------------------------------------------------------- outils
def new_context():
    ctx = QgsProcessingContext()
    ctx.setProject(QgsProject.instance())
    return ctx


def run(alg, params, ctx=None):
    ctx = ctx or new_context()
    fb = Feedback()
    res = processing.run(alg, params, context=ctx, feedback=fb)
    return res, ctx, fb


def layer(res_value, ctx):
    if isinstance(res_value, QgsVectorLayer):
        return res_value
    return QgsProcessingUtils.mapLayerFromString(res_value, ctx)


def values(lyr, field):
    idx = lyr.fields().lookupField(field)
    out = []
    for f in lyr.getFeatures():
        v = f.attributes()[idx]
        out.append(None if v is None or (hasattr(v, 'isNull') and v.isNull()) else v)
    return out


def guarded(name):
    def deco(fn):
        def wrapper(*a, **k):
            try:
                fn(*a, **k)
            except Exception as e:  # noqa: BLE001 - un essai rapporte toute panne
                record(name, False, 'exception {}: {}'.format(type(e).__name__, str(e)[:300]))
                traceback.print_exc()
        return wrapper
    return deco


def gpkg(name):
    return os.path.join(WORK, name + '.gpkg')


# ---------------------------------------------------------------- chargement du plugin
def load_plugin():
    # QGIS de bureau renseigne toujours la langue ; un profil vierge sans interface ne le fait pas.
    from qgis.core import QgsSettings
    QgsSettings().setValue('locale/userLocale', 'fr_CH')
    parent, pkg_name = os.path.split(PLUGIN_DIR)
    sys.path.insert(0, parent)
    pkg = importlib.import_module(pkg_name)
    plugin = pkg.classFactory(None)
    plugin.initProcessing()
    provider = QgsApplication.processingRegistry().providerById('visualist')
    algs = sorted(a.id() for a in provider.algorithms()) if provider else []
    return plugin, algs


# ---------------------------------------------------------------- essais
@guarded('choroplethmap: comptes et ponderation')
def t_choropleth(pts, polys):
    res, ctx, fb = run('visualist:choroplethmap', {'POLYGONS': polys, 'POINTS': pts, 'WEIGHT': 'pop',
                                                   'MULTIPLIER': 100, 'FIELD': 'NUMPOINTS',
                                                   'OUTPUT': 'TEMPORARY_OUTPUT'})
    out = layer(res['OUTPUT'], ctx)
    expected = {}
    for f in polys.getFeatures():
        r = f.geometry().boundingBox()
        expected[f['pid']] = sum(1 for p in POINTS if r.xMinimum() < X0 + p[0] < r.xMaximum()
                                 and r.yMinimum() < Y0 + p[1] < r.yMaximum())
    got, weighted_ok, worst = {}, True, ''
    for f in out.getFeatures():
        got[f['pid']] = f['NUMPOINTS']
        exp_w = expected[f['pid']] * 100.0 / f['pop']
        w = f['NUMPOINTS_WEIGHTED']
        if w is None or abs(float(w) - exp_w) > 1e-6:
            weighted_ok = False
            worst = 'pid {} : pondere {} attendu {:.4f}'.format(f['pid'], w, exp_w)
    ok_counts = got == expected
    rtype = out.renderer().type() if out.renderer() else None
    record('choroplethmap: comptes', ok_counts, 'somme {} (attendu {})'.format(sum(v or 0 for v in got.values()),
                                                                             sum(expected.values())))
    record('choroplethmap: ponderation non tronquee', weighted_ok, worst or 'toutes les valeurs exactes')
    record('choroplethmap: symbologie', rtype == 'graduatedSymbol', 'renderer {}'.format(rtype))


@guarded('gridmap: aucun point perdu ni compte deux fois')
def t_grid(pts, out_def='TEMPORARY_OUTPUT', label='memoire'):
    ext = pts.extent()
    extent = '{},{},{},{} [EPSG:2056]'.format(ext.xMinimum(), ext.xMaximum(), ext.yMinimum(), ext.yMaximum())
    res, ctx, fb = run('visualist:gridmap', {'POINTS': pts, 'EXTENT': extent, 'GRID': 100,
                                             'FIELD': 'NUMPOINTS', 'OUTPUT': out_def})
    out = layer(res['OUTPUT'], ctx)
    total = sum(v or 0 for v in values(out, 'NUMPOINTS'))
    record('gridmap ({}): somme des cellules'.format(label), total == N_POINTS,
           'somme {} (attendu {}), {} cellules'.format(total, N_POINTS, out.featureCount()))


@guarded('proportionalsymbolsmap')
def t_proportional(pts, polys):
    res, ctx, fb = run('visualist:proportionalsymbolsmap', {'POINTS': pts, 'FIELD': 'NUMPOINTS',
                                                            'OUTPUT': 'TEMPORARY_OUTPUT'})
    out = layer(res['OUTPUT'], ctx)
    unique = len(set((p[0], p[1]) for p in POINTS))
    total = sum(values(out, 'NUMPOINTS'))
    record('proportionalsymbolsmap sans polygones', out.featureCount() == unique and total == N_POINTS,
           '{} lieux (attendu {}), somme {} (attendu {})'.format(out.featureCount(), unique, total, N_POINTS))
    res, ctx, fb = run('visualist:proportionalsymbolsmap', {'POINTS': pts, 'POLYGONS': polys, 'FIELD': 'NUMPOINTS',
                                                            'OUTPUT': 'TEMPORARY_OUTPUT'})
    out = layer(res['OUTPUT'], ctx)
    total = sum(v or 0 for v in values(out, 'NUMPOINTS'))
    record('proportionalsymbolsmap avec polygones', out.featureCount() == 25 and total == N_POINTS,
           '{} centroides (attendu 25), somme {} (attendu {})'.format(out.featureCount(), total, N_POINTS))


@guarded('graduatedlinemap')
def t_graduated(pts, lines, extra=None, label='distance seule', out_def=None):
    params = {'LINES': lines, 'POINTS': pts, 'DIST': 100, 'FIELD': 'NUMPOINTS',
              'OUTPUT_LINE': out_def[0] if out_def else 'TEMPORARY_OUTPUT',
              'OUTPUT_POINT': out_def[1] if out_def else 'TEMPORARY_OUTPUT'}
    params.update(extra or {})
    res, ctx, fb = run('visualist:graduatedlinemap', params)
    out = layer(res['OUTPUT_LINE'], ctx)
    got = {f['lid']: f['NUMPOINTS'] for f in out.getFeatures()}
    # Attendu, calcule a la main : avenue (lid 2) 12 points du groupe + (420,480) = 13 ;
    # rue (lid 1) 3 doublons + (450,150) a exactement 100 m = 4 ; (150,450) et (330,490) sont a plus de 100 m.
    expected = {1: 4, 2: 13}
    record('graduatedlinemap ({})'.format(label), got == expected, 'mesure {} attendu {}'.format(got, expected))


@guarded('graduatedsegmentedlinemap')
def t_segmented(pts, lines):
    res, ctx, fb = run('visualist:graduatedsegmentedlinemap', {'LINES': lines, 'SEGMENT_SIZE': 100, 'POINTS': pts,
                                                               'DIST': 100, 'FIELD': 'NUMPOINTS',
                                                               'OUTPUT_LINE': 'TEMPORARY_OUTPUT',
                                                               'OUTPUT_POINT': 'TEMPORARY_OUTPUT'})
    key = 'OUTPUT_LINE' if 'OUTPUT_LINE' in res else 'LineMap'
    out = layer(res[key], ctx)
    total = sum(v or 0 for v in values(out, 'NUMPOINTS'))
    record('graduatedsegmentedlinemap', total == 17 and out.featureCount() > 2,
           'cles {} ; somme {} (attendu 17) sur {} segments'.format(sorted(res.keys()), total, out.featureCount()))


@guarded('nearestneighboursmap')
def t_nnclusters(pts, out_def='TEMPORARY_OUTPUT', label='memoire'):
    res, ctx, fb = run('visualist:nearestneighboursmap', {'POINTS': pts, 'DIST': 20, 'COUNT': 5, 'OUTPUT': out_def})
    out = layer(res['OUTPUT'], ctx)
    counts = values(out, 'COUNT')
    inside = 0
    for f in out.getFeatures():
        g = f.geometry()
        inside += sum(1 for p in POINTS if g.contains(QgsGeometry.fromPointXY(QgsPointXY(X0 + p[0], Y0 + p[1]))))
    ok = out.featureCount() >= 1 and sum(counts) <= N_POINTS and all(c > 0 for c in counts)
    record('nearestneighboursmap ({})'.format(label), ok,
           '{} groupes, effectifs {}, points couverts {}'.format(out.featureCount(), counts, inside))


def t_edges(pts, out_def=None, label='memoire'):
    """Rend une copie en memoire des aretes (pour flowmap), ou None si l'essai echoue."""
    try:
        return _t_edges(pts, out_def, label)
    except Exception as e:  # noqa: BLE001
        record('pointstoedge ({})'.format(label), False, 'exception {}: {}'.format(type(e).__name__, str(e)[:300]))
        traceback.print_exc()
        return None


def _t_edges(pts, out_def, label):
    res, ctx, fb = run('visualist:pointstoedge', {'INPUT': pts, 'GROUP_FIELD': 'grp', 'ORDER_FIELD': 'ordr',
                                                  'FIELDS': ['road'],
                                                  'OUTPUT_LINE': out_def[0] if out_def else 'TEMPORARY_OUTPUT',
                                                  'OUTPUT_POINT': out_def[1] if out_def else 'TEMPORARY_OUTPUT'})
    lines = layer(res['OUTPUT_LINE'], ctx)
    ends = layer(res['OUTPUT_POINT'], ctx) if 'OUTPUT_POINT' in res else None
    # Attendu : groupe A 2 aretes, groupe B 2 aretes (dont une de longueur nulle) ; NULL ignore.
    record('pointstoedge ({}): aretes'.format(label), lines.featureCount() == 4,
           '{} aretes (attendu 4)'.format(lines.featureCount()))
    if ends is not None:
        dup = [f for f in ends.getFeatures()
               if f.geometry().asPoint().distance(QgsPointXY(X0 + 260, Y0 + 250)) < 1e-6]
        detail = 'absent'
        ok = False
        if dup:
            f = dup[0]
            detail = 'COUNT {} IN {} OUT {} (attendu 5/2/3)'.format(f['COUNT'], f['COUNT_IN'], f['COUNT_OUT'])
            ok = (f['COUNT'], f['COUNT_IN'], f['COUNT_OUT']) == (5, 2, 3)
        record('pointstoedge ({}): extremites'.format(label), ok and ends.featureCount() == 4,
               '{} extremites (attendu 4) ; doublon {}'.format(ends.featureCount(), detail))
    copy = lines.materialize(QgsFeatureRequest())
    QgsProject.instance().addMapLayer(copy, False)
    return copy


@guarded('flowmap')
def t_flow(edges, max_distance, label):
    res, ctx, fb = run('visualist:flowmap', {'INPUT': edges, 'INITIAL_STEP_SIZE': 100, 'COMPATIBILITY': 0.6,
                                             'CYCLES': 3, 'ITERATIONS': 20, 'MAX_DISTANCE': max_distance,
                                             'OUTPUT': 'TEMPORARY_OUTPUT'})
    out = layer(res['OUTPUT'], ctx)
    bad = [f.id() for f in out.getFeatures() if f.geometry().isNull() or
           any(math.isnan(v.x()) or math.isnan(v.y()) for v in f.geometry().vertices())]
    # Les aretes de longueur nulle sont retirees par la reparation des geometries (comportement d'origine).
    drawable = sum(1 for f in edges.getFeatures() if f.geometry().length() > 0)
    record('flowmap ({})'.format(label), out.featureCount() >= drawable and not bad,
           '{} entites pour {} aretes tracables, {} geometries invalides'.format(out.featureCount(), drawable,
                                                                                 len(bad)))


@guarded('lisamap')
def t_lisa(polys, lisa, w, k, label):
    params = {'POLYGONS': polys, 'FIELD': 'val', 'LISA': lisa, 'W': w, 'OUTPUT': 'TEMPORARY_OUTPUT'}
    if k:
        params['DISTANCE'] = k
    res, ctx, fb = run('visualist:lisamap', params)
    out = layer(res['OUTPUT'], ctx)
    zf = 'MORANS_Z' if lisa == 0 else 'GETISORD_Z'
    z = {f['pid']: f[zf] for f in out.getFeatures()}
    hot = [z[p] for p in (0, 1, 5, 6)]
    ok = out.featureCount() == 25 and all(v is not None for v in z.values()) and min(hot) > 0
    detail = '{} entites ; z du foyer {}'.format(out.featureCount(), [round(v, 2) for v in hot])
    if lisa == 0:
        c = {f['pid']: f['MORANS_C'] for f in out.getFeatures()}
        detail += ' ; types {}'.format([c[p] for p in (0, 1, 5, 6)])
    record('lisamap ({})'.format(label), ok, detail)


@guarded('lisamap: polygone sans geometrie (issue 13)')
def t_lisa_null_geometry(polys):
    """Un polygone sans geometrie faisait echouer pysal (struct.error) ; il est maintenant ecarte."""
    with_null = polys.materialize(QgsFeatureRequest())
    f = QgsFeature(with_null.fields())
    f.setAttributes([99, 99, 3.0])
    with_null.dataProvider().addFeatures([f])
    moran_i = {}
    for name, lyr in (('reference', polys), ('avec nulle', with_null)):
        res, ctx, fb = run('visualist:lisamap', {'POLYGONS': lyr, 'FIELD': 'val', 'LISA': 0, 'W': 0,
                                                 'OUTPUT': 'TEMPORARY_OUTPUT'})
        out = layer(res['OUTPUT'], ctx)
        moran_i[name] = {g['pid']: round(g['MORANS_I'], 9) for g in out.getFeatures()}
        if name == 'avec nulle':
            warned = 'no geometry' in fb.text()
    ok = len(moran_i['avec nulle']) == 25 and moran_i['avec nulle'] == moran_i['reference'] and warned
    record('lisamap (polygone sans geometrie, issue 13)', ok,
           '{} entites ; MORANS_I identiques a la reference : {} ; avertissement : {}'.format(
               len(moran_i['avec nulle']), moran_i['avec nulle'] == moran_i['reference'], warned))


@guarded('lisamap: seuil de significativite (issue 19)')
def t_lisa_threshold(polys):
    """Seuil par defaut 0,05 : MORANS_C vaut NS exactement quand MORANS_P depasse le seuil, et la carte
    est classee sur MORANS_C. Seuil vide : aucun NS. Les p-values sont des permutations aleatoires : l'essai
    verifie la coherence de chaque sortie, pas des valeurs fixes."""
    details = []
    ok = True
    for label, extra in (('defaut', {}), ('0,2', {'SIGNIFICANCE': 0.2}), ('vide', {'SIGNIFICANCE': None})):
        params = {'POLYGONS': polys, 'FIELD': 'val', 'LISA': 0, 'W': 0, 'OUTPUT': 'TEMPORARY_OUTPUT'}
        params.update(extra)
        res, ctx, fb = run('visualist:lisamap', params)
        out = layer(res['OUTPUT'], ctx)
        rows = [(f['MORANS_P'], f['MORANS_C']) for f in out.getFeatures()]
        threshold = {'defaut': 0.05, '0,2': 0.2, 'vide': None}[label]
        if threshold is None:
            coherent = all(c in ('HH', 'HL', 'LH', 'LL') for p, c in rows)
        else:
            coherent = all((c == 'NS') == (p > threshold) for p, c in rows)
        renderer = out.renderer()
        categorized = renderer is not None and renderer.type() == 'categorizedSymbol' and \
            renderer.classAttribute() == 'MORANS_C'
        n_ns = sum(1 for p, c in rows if c == 'NS')
        ok = ok and coherent and categorized and len(rows) == 25
        details.append('{} : {} NS sur {}, coherent {}, carte par classe {}'.format(
            label, n_ns, len(rows), coherent, categorized))
    record('lisamap (seuil de significativite, issue 19)', ok, ' ; '.join(details))


@guarded('nearestneighbouranalysis')
def t_nna(pts):
    html = os.path.join(WORK, 'nna.html')
    res, ctx, fb = run('visualist:nearestneighbouranalysis', {'INPUT': pts, 'K': 3, 'OUTPUT_HTML_FILE': html})
    size = os.path.getsize(html) if os.path.exists(html) else 0
    m = re.search(r"Results: (\{.*\})", fb.text())
    observed = None
    if m:
        txt = m.group(1)
        mm = re.search(r"1: \{[^}]*'OBSERVED_MD': ([0-9.eE+-]+)", txt)
        observed = float(mm.group(1)) if mm else None
    # Reference : distance planaire au plus proche voisin (EPSG:2056 est metrique).
    coords = [(X0 + p[0], Y0 + p[1]) for p in POINTS]
    nn = []
    for i, a in enumerate(coords):
        nn.append(min(math.hypot(a[0] - b[0], a[1] - b[1]) for j, b in enumerate(coords) if j != i))
    reference = sum(nn) / len(nn)
    ok = size > 1000 and observed is not None and abs(observed - reference) / reference < 0.01
    record('nearestneighbouranalysis', ok, 'html {} octets ; distance moyenne k=1 mesuree {} reference {:.3f}'.format(
        size, observed, reference))


def main():
    print('QGIS', Qgis.version(), '| Python', sys.version.split()[0], '| plugin', PLUGIN_DIR, flush=True)
    try:
        plugin, algs = load_plugin()
        record('chargement du plugin', len(algs) >= 10, 'algorithmes: {}'.format(', '.join(algs)))
    except Exception as e:  # noqa: BLE001
        record('chargement du plugin', False, 'exception {}: {}'.format(type(e).__name__, str(e)[:300]))
        traceback.print_exc()
        return finish()

    pts, polys, lines = make_points(), make_polygons(), make_lines()
    mpts = make_points(multi=True)
    for l in (pts, polys, lines, mpts):
        QgsProject.instance().addMapLayer(l, False)

    t_choropleth(pts, polys)
    t_grid(pts)
    t_grid(pts, gpkg('grid'), 'gpkg')
    t_proportional(pts, polys)
    t_graduated(pts, lines)
    t_graduated(pts, lines, {'LINES_ROAD_NAMES': 'name', 'POINTS_ROAD_NAMES': 'road'}, 'avec noms de rues')
    t_graduated(pts, lines, {'LINES_ROAD_NAMES': 'name'}, 'nom de rue cote lignes seulement')
    t_graduated(pts, lines, label='gpkg', out_def=(gpkg('gl_lines'), gpkg('gl_points')))
    t_segmented(pts, lines)
    t_nnclusters(pts)
    t_nnclusters(pts, gpkg('nnc'), 'gpkg')
    edges = t_edges(pts)
    t_edges(pts, (gpkg('edges'), gpkg('edge_points')), 'gpkg')
    if edges is not None:
        t_flow(edges, 0, 'sans fusion')
        t_flow(edges, 5, 'avec fusion')
    t_lisa(polys, 0, 0, None, 'Moran, reine')
    t_lisa(polys, 0, 1, None, 'Moran, tour')
    t_lisa(polys, 0, 2, None, 'Moran, fou')
    t_lisa(polys, 0, 3, 4, 'Moran, 4 voisins')
    t_lisa(polys, 1, 0, None, 'Getis-Ord, reine')
    t_lisa_null_geometry(polys)
    t_lisa_threshold(polys)
    t_nna(pts)

    # Couches multipoints (cas courant des GeoPackage)
    t_proportional_multi(mpts)
    t_nnclusters(mpts, label='multipoints')
    t_edges(mpts, label='multipoints')
    t_graduated(mpts, lines, label='multipoints')
    t_nna_multi(mpts)
    return finish()


@guarded('proportionalsymbolsmap multipoints')
def t_proportional_multi(mpts):
    res, ctx, fb = run('visualist:proportionalsymbolsmap', {'POINTS': mpts, 'FIELD': 'NUMPOINTS',
                                                            'OUTPUT': 'TEMPORARY_OUTPUT'})
    out = layer(res['OUTPUT'], ctx)
    total = sum(values(out, 'NUMPOINTS'))
    record('proportionalsymbolsmap multipoints', total == N_POINTS, 'somme {} (attendu {})'.format(total, N_POINTS))


@guarded('nearestneighbouranalysis multipoints')
def t_nna_multi(mpts):
    html = os.path.join(WORK, 'nna_multi.html')
    res, ctx, fb = run('visualist:nearestneighbouranalysis', {'INPUT': mpts, 'K': 3, 'OUTPUT_HTML_FILE': html})
    size = os.path.getsize(html) if os.path.exists(html) else 0
    record('nearestneighbouranalysis multipoints', size > 1000, 'html {} octets'.format(size))


def finish():
    ok = sum(1 for r in RESULTS if r['ok'])
    print('RESUME: {} reussis sur {} ; Qgis {}'.format(ok, len(RESULTS), Qgis.version()), flush=True)
    out = os.environ.get('VISUALIST_TEST_JSON')
    if out:
        with open(out, 'w', encoding='utf-8') as fh:
            json.dump({'qgis': Qgis.version(), 'python': sys.version.split()[0], 'results': RESULTS}, fh,
                      ensure_ascii=False, indent=1)
    QgsProject.instance().clear()
    try:
        QGIS_APP.exitQgis()
    except Exception:  # noqa: BLE001
        pass
    shutil.rmtree(WORK, ignore_errors=True)
    return 0 if ok == len(RESULTS) else 1


if __name__ == '__main__':
    sys.exit(main())
