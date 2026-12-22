# -*- coding: utf-8 -*-
"""
Essai dans QGIS de bureau : chargement du plugin par l'interface, rapport HTML affiche, dechargement.

Lance par QGIS lui-meme, avec un profil temporaire pour ne pas toucher aux reglages de l'utilisateur :
    set VISUALIST_PLUGIN_DIR=<dossier du plugin>
    set VISUALIST_SMOKE_OUT=<fichier json de resultat>
    qgis.bat --profiles-path <dossier temporaire> --nologo --noversioncheck --code tests\\desktop_smoke.py
Le script ecrit son resultat puis ferme QGIS.
"""

import importlib
import json
import os
import sys
import tempfile
import traceback

from qgis.PyQt.QtCore import QCoreApplication, Qt, QTimer
from qgis.core import Qgis, QgsApplication, QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer
from qgis.utils import iface

PLUGIN_DIR = os.environ['VISUALIST_PLUGIN_DIR']
OUT = os.environ['VISUALIST_SMOKE_OUT']
STATE = {'qgis': Qgis.version(),
         'share_opengl_contexts': QCoreApplication.testAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts),
         'steps': []}
HOLD = {}


def save():
    with open(OUT, 'w', encoding='utf-8') as fh:
        json.dump(STATE, fh, indent=1, default=str)


def run_step(name, func):
    try:
        STATE[name] = func()
        STATE['steps'].append(name)
    except Exception:  # noqa: BLE001
        STATE[name + '_error'] = traceback.format_exc()
    save()


def load():
    parent, pkg_name = os.path.split(PLUGIN_DIR)
    sys.path.insert(0, parent)
    pkg = importlib.import_module(pkg_name)
    HOLD['pkg_name'] = pkg_name
    HOLD['plugin'] = pkg.classFactory(iface)
    HOLD['plugin'].initGui()
    provider = QgsApplication.processingRegistry().providerById('visualist')
    webdialog = importlib.import_module(pkg_name + '.utils.webdialog')
    HOLD['webdialog'] = webdialog
    # Le repli vers le navigateur est enregistre au lieu d'ouvrir un navigateur sur la machine d'essai.
    STATE['browser_fallbacks'] = []
    webdialog.open_in_browser = lambda path: STATE['browser_fallbacks'].append(os.path.basename(path))
    return {'algorithms': len(provider.algorithms()) if provider else 0,
            'web_view': webdialog.QWebView.__name__ if webdialog.QWebView else None,
            'import_errors': webdialog.IMPORT_ERRORS}



def watch(view, key):
    """Records the loading of a web view in STATE[key]."""
    info = STATE.setdefault(key, {'view_class': type(view).__name__, 'load_events': [], 'progress_max': 0})

    def finished(ok):
        info['load_events'].append(ok)
        if ok and 'WebEngine' in type(view).__name__:  # asynchronous JavaScript
            view.page().runJavaScript("document.getElementsByClassName('plotly').length + '/' + "
                                      "document.body.innerText.length",
                                      lambda n: info.__setitem__('js_plotly_divs/text_length', n))
        save()

    def progress(p):
        info['progress_max'] = max(p, info['progress_max'])

    view.loadFinished.connect(finished)
    view.loadProgress.connect(progress)
    page = view.page()
    if hasattr(page, 'renderProcessTerminated'):
        page.renderProcessTerminated.connect(
            lambda status, code: info.setdefault('render_process_terminated', [str(status), code]))


def open_report(html, key):
    dialogs = HOLD['webdialog']._OPEN_DIALOGS
    before = len(dialogs)
    HOLD['webdialog'].show_report(html, iface.mainWindow(), key)
    if len(dialogs) > before:
        view = dialogs[-1].layout().itemAt(0).widget()
        HOLD.setdefault('views', {})[key] = view
        watch(view, key)
        return {'dialog_visible': dialogs[-1].isVisible()}
    return {'dialog': None}


def tiny():
    html = os.path.join(tempfile.mkdtemp(prefix='visualist_smoke_'), 'tiny.html')
    with open(html, 'w', encoding='utf-8') as fh:
        fh.write('<html><body><p>Visualist</p></body></html>')
    return open_report(html, 'tiny_page')


def report():
    import processing
    layer = QgsVectorLayer('Point?crs=EPSG:2056', 'points', 'memory')
    feats = []
    for i in range(40):
        f = QgsFeature()
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(2538000 + (i * 37) % 500, 1152000 + (i * 53) % 400)))
        feats.append(f)
    layer.dataProvider().addFeatures(feats)
    html = os.path.join(tempfile.mkdtemp(prefix='visualist_smoke_'), 'nn.html')
    before = len(HOLD['webdialog']._OPEN_DIALOGS)
    processing.run('visualist:nearestneighbouranalysis', {'INPUT': layer, 'K': 3, 'OUTPUT_HTML_FILE': html})
    dialogs = HOLD['webdialog']._OPEN_DIALOGS
    result = {'html_bytes': os.path.getsize(html), 'new_dialogs': len(dialogs) - before}
    if len(dialogs) > before:
        view = dialogs[-1].layout().itemAt(0).widget()
        HOLD.setdefault('views', {})['nn_report'] = view
        watch(view, 'nn_report')
        result['dialog_visible'] = dialogs[-1].isVisible()
    return result


def check_views():
    out = {'open_dialogs': len(HOLD['webdialog']._OPEN_DIALOGS)}
    for key, view in HOLD.get('views', {}).items():
        try:
            entry = {'url': view.url().toLocalFile(), 'shown_in_qgis': view.window().isVisible()}
        except RuntimeError:  # dialog deleted after the fall back to the web browser
            out[key] = 'fenetre supprimee'
            continue
        if 'WebEngine' not in type(view).__name__:  # QtWebKit: synchronous JavaScript
            entry['plotly_divs/text_length'] = view.page().mainFrame().evaluateJavaScript(
                "document.getElementsByClassName('plotly').length + '/' + document.body.innerText.length")
            entry['typeof_Plotly/main_svg/graph_divs/Promise/Symbol'] = view.page().mainFrame().evaluateJavaScript(
                "typeof window.Plotly + '/' + document.querySelectorAll('.main-svg').length + '/' + "
                "document.querySelectorAll('.plotly-graph-div').length + '/' + typeof Promise + '/' + typeof Symbol")
            entry['user_agent'] = view.page().mainFrame().evaluateJavaScript('navigator.userAgent')
        out[key] = entry
    return out


def unload():
    for dialog in list(HOLD['webdialog']._OPEN_DIALOGS):
        dialog.close()
    HOLD['plugin'].unload()
    return {'provider_after_unload': QgsApplication.processingRegistry().providerById('visualist') is not None}


def finish():
    run_step('views', check_views)
    run_step('unload', unload)
    STATE['done'] = True
    save()
    QgsProject.instance().setDirty(False)
    iface.actionExit().trigger()


def start():
    run_step('load', load)
    run_step('tiny', tiny)
    run_step('report', report)
    QTimer.singleShot(int(os.environ.get('VISUALIST_SMOKE_WAIT', '20')) * 1000, finish)


save()
QTimer.singleShot(2000, start)