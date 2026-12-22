# -*- coding: utf-8 -*-
"""
Controle complementaire, sans interface : les modules presents mais non enregistres doivent se charger.

Usage (Windows, installeur OSGeo4W) :
    "C:\\Program Files\\QGIS 3.44.16\\bin\\python-qgis-ltr.bat" tests\\check_modules.py
    "C:\\Program Files\\QGIS 4.4.0\\bin\\python-qgis.bat"       tests\\check_modules.py

La fenetre des rapports HTML ne s'eprouve pas ici : sous la plateforme Qt "offscreen", QtWebKit (3.44) et
QtWebEngine (4.4) plantent dans la plateforme elle-meme (mesure le 22.12.2026). Elle s'eprouve dans QGIS de
bureau avec tests/desktop_smoke.py.
"""

import importlib
import os
import sys
import tempfile

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix='visualist_modules_')
PROFILE = os.path.join(WORK, 'profile')
os.makedirs(PROFILE)

from qgis.core import Qgis, QgsApplication  # noqa: E402

APP = QgsApplication([], False, PROFILE)
APP.initQgis()
sys.path.insert(0, os.path.join(QgsApplication.pkgDataPath(), 'python', 'plugins'))
from processing.core.Processing import Processing  # noqa: E402
Processing.initialize()

parent, pkg_name = os.path.split(PLUGIN_DIR)
sys.path.insert(0, parent)
results = []


def record(name, ok, detail=''):
    results.append(ok)
    print('[{}] {} :: {}'.format('OK ' if ok else 'ECHEC', name, detail))


print('QGIS {}'.format(Qgis.version()))
for module_name, class_name in (('DistanceAnalysis', 'DistanceAnalysis'),
                                ('MeetingPoints', 'MeetingPointsAnalysis'),
                                ('TimeFormater', None),
                                ('utils.webdialog', None)):
    try:
        module = importlib.import_module('{}.{}'.format(pkg_name, module_name))
        if class_name:
            alg = getattr(module, class_name)()
            alg.initAlgorithm()
            detail = '{} parametres'.format(len(alg.parameterDefinitions()))
        else:
            detail = 'importe'
        record('module {}'.format(module_name), True, detail)
    except Exception as exc:  # noqa: BLE001
        record('module {}'.format(module_name), False, repr(exc))

print('RESUME: {} reussis sur {}'.format(sum(results), len(results)))
APP.exitQgis()
