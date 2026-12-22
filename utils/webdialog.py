# -*- coding: utf-8 -*-
"""
Shows the HTML reports (plotly charts) produced by some Visualist algorithms.

QtWebKit exists in QGIS 3 only, QtWebEngine in the QGIS 4 builds that ship it. The report is shown in a
QGIS dialog with the first of them that can be imported, otherwise it is opened in the default web browser.
The dialog is shown only once the report is displayed. If the web view cannot display it, the report is
opened in the web browser instead. Measured on Windows (22.12.2026): with QGIS 3.44 the QtWebKit engine cannot
run the plotly.js of plotly 7; with QGIS 4.4 the QtWebEngine render process cannot start inside its sandbox.
"""

from qgis.PyQt.QtCore import QTimer, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import QDialog, QVBoxLayout

IMPORT_ERRORS = []  # why no web view could be imported, for diagnosis
try:
    from qgis.PyQt.QtWebKitWidgets import QWebView
except ImportError as exc_webkit:
    IMPORT_ERRORS.append(str(exc_webkit))
    try:
        from qgis.PyQt.QtWebEngineWidgets import QWebEngineView as QWebView
    except ImportError as exc_webengine:
        IMPORT_ERRORS.append(str(exc_webengine))
        QWebView = None

# Dialogs kept alive until they are closed
_OPEN_DIALOGS = []

# 'ok' when the page has no plotly chart, or when plotly.js could run. The QtWebKit of QGIS 3 (a 2016 engine)
# cannot run the plotly.js of recent plotly versions: the chart would stay blank.
_CHECK_JS = ("(document.querySelector('.plotly-graph-div') === null || typeof window.Plotly !== 'undefined')"
             " ? 'ok' : 'plotly'")
# Time given to the web view to display the report before it is opened in the web browser
_TIMEOUT_MS = 30000


def open_in_browser(file_path):
    """Open a local file in the default web browser."""
    return QDesktopServices.openUrl(QUrl.fromLocalFile(file_path))


def show_report(file_path, parent=None, title='Visualist'):
    """Show an HTML file in a dialog, or in the web browser when no web view is available.

    Returns the dialog, or None when the file was given to the web browser.
    """
    if QWebView is None:
        open_in_browser(file_path)
        return None
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    layout = QVBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    view = QWebView()
    layout.addWidget(view)
    dialog.setLayout(layout)
    dialog.resize(1000, 700)
    _OPEN_DIALOGS.append(dialog)
    dialog.finished.connect(lambda _result, d=dialog: _OPEN_DIALOGS.remove(d) if d in _OPEN_DIALOGS else None)

    # The dialog is shown only once the report is displayed. Otherwise the report goes to the web browser.
    decided = []

    def show_dialog():
        if not decided:
            decided.append('dialog')
            timer.stop()
            dialog.show()

    def fall_back():
        if not decided:
            decided.append('browser')
            timer.stop()
            open_in_browser(file_path)
            if dialog in _OPEN_DIALOGS:
                _OPEN_DIALOGS.remove(dialog)
            dialog.deleteLater()

    def checked(result):
        show_dialog() if result == 'ok' else fall_back()

    def loaded(ok):
        if not ok:
            fall_back()
            return
        page = view.page()
        if hasattr(page, 'runJavaScript'):  # QtWebEngine: asynchronous
            page.runJavaScript(_CHECK_JS, checked)
        else:  # QtWebKit
            checked(page.mainFrame().evaluateJavaScript(_CHECK_JS))

    timer = QTimer(dialog)
    timer.setSingleShot(True)
    timer.timeout.connect(fall_back)
    view.loadFinished.connect(loaded)
    page = view.page()
    if hasattr(page, 'renderProcessTerminated'):  # QtWebEngine
        page.renderProcessTerminated.connect(
            lambda status, _code: None if getattr(status, 'name', '') == 'NormalTerminationStatus' else fall_back())
    timer.start(_TIMEOUT_MS)
    view.load(QUrl.fromLocalFile(file_path))
    return dialog
