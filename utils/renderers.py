# -*- coding: utf-8 -*-
#-----------------------------------------------------------
#
# Custom renderer functions for maps
#
# Copyright (C) 2013  Quentin Rossy
#
#-----------------------------------------------------------

import math

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QFont
from qgis.core import (Qgis,
                       QgsCategorizedSymbolRenderer,
                       QgsClassificationEqualInterval,
                       QgsClassificationJenks,
                       QgsExpression,
                       QgsFillSymbol,
                       QgsGradientColorRamp,
                       QgsGraduatedSymbolRenderer,
                       QgsMessageLog,
                       QgsPalLayerSettings,
                       QgsProperty,
                       QgsRendererCategory,
                       QgsRendererRange,
                       QgsSingleSymbolRenderer,
                       QgsSymbol,
                       QgsTextBufferSettings,
                       QgsTextFormat,
                       QgsVectorLayerSimpleLabeling)

from .common import is_null

log = lambda m: QgsMessageLog.logMessage(m, "Visualist")  # noqa: E731

POINT = 'point'
LINE = 'line'


class MapRender(object):

    def __init__(self, layer):
        self.l = layer
        self.prov = self.l.dataProvider()

    def _min_max(self, field):
        idx = self.l.fields().lookupField(field)
        if idx < 0:
            return None, None
        mn, mx = self.l.minimumAndMaximumValue(idx)
        if is_null(mn) or is_null(mx):
            return None, None
        return float(mn), float(mx)

    def setDataDefinedSize(self, symbol, field, type):
        mn, mx = self._min_max(field)
        col = QgsExpression.quotedColumnRef(field)
        if mn is None or mx <= mn:
            # A single value (or none): a fixed size, instead of a scale whose domain is empty
            # (scale_exp would return NULL and the symbols would get a size of 0).
            if type == LINE:
                symbol.setWidth(1.0)
            else:
                symbol.setSize(4.0)
            return
        if type == LINE:
            exp = "coalesce(0.5*scale_linear({}, {}, {}, 1, 10), 0)".format(col, mn, mx)
            symbol.setDataDefinedWidth(QgsProperty.fromExpression(exp))
        else:
            if mn <= 0:
                min_scale, max_scale = 0.0, 20.0
            else:
                max_scale = 20.0
                min_scale = (max_scale * math.sqrt(mn)) / math.sqrt(mx)
                if min_scale < 1:
                    min_scale = 1.0
                    max_scale = math.sqrt(mx) / math.sqrt(mn)
            exp = "coalesce(scale_exp({}, {}, {}, {}, {}, 0.5), 0)".format(col, mn, mx, min_scale, max_scale)
            symbol.setDataDefinedSize(QgsProperty.fromExpression(exp))

    def prop(self, cntField, labelField=None, type=POINT, color=QColor(Qt.GlobalColor.black), trans=0.7):
        labelField = cntField if labelField is None else labelField
        geometry_type = Qgis.GeometryType.Line if type == LINE else Qgis.GeometryType.Point
        s = QgsSymbol.defaultSymbol(geometry_type)
        myRenderer = QgsSingleSymbolRenderer(s)
        self.setDataDefinedSize(myRenderer.symbol(), cntField, type)
        myRenderer.symbol().setColor(QColor(color))
        myRenderer.symbol().setOpacity(trans)
        self.l.setRenderer(myRenderer)
        self.setLabels(labelField)
        return myRenderer

    def choropleth(self, cntField, classes=7, labelField=None):
        labelField = cntField if labelField is None else labelField

        props = {"outline_color": "255,255,255,255",
                 "outline_style": "solid",
                 "outline_width": "0.26",
                 "outline_width_unit": "MM"}

        renderer = QgsGraduatedSymbolRenderer()
        renderer.setSourceSymbol(QgsFillSymbol.createSimple(props))
        renderer.setClassAttribute(cntField)
        renderer.setClassificationMethod(QgsClassificationJenks())
        renderer.setSourceColorRamp(QgsGradientColorRamp(QColor(230, 230, 230), QColor(50, 50, 50)))
        renderer.setGraduatedMethod(Qgis.GraduatedMethod.Color)
        renderer.updateClasses(self.l, classes)

        self.setLabels(labelField, filter=0)
        self.l.setRenderer(renderer)
        return renderer

    def zscore(self, cntField):
        mn, mx = self._min_max(cntField)
        minimum = mn if mn is not None and mn < -2.576 else -2.576
        maximum = mx if mx is not None and mx > 2.576 else 2.576
        zstep = [minimum, -2.576, -1.960, -1.645, -0.674, 0, 0,
                 0.674, 1.645, 1.960, 2.576, maximum]
        colors = [QColor(103, 0, 31),
                  QColor(178, 24, 43),
                  QColor(214, 96, 77),
                  QColor(244, 165, 130),
                  QColor(253, 219, 199),
                  QColor(247, 247, 247),
                  QColor(209, 229, 240),
                  QColor(146, 197, 222),
                  QColor(67, 147, 195),
                  QColor(33, 102, 172),
                  QColor(5, 48, 97)]
        myRangeList = []
        for i in range(len(colors)):
            myMin = zstep[i]
            myMax = zstep[i + 1]
            myLabel = "%.3f - %.3f" % (myMin, myMax)
            mySymbol = QgsSymbol.defaultSymbol(Qgis.GeometryType.Polygon)
            mySymbol.setColor(colors[len(colors) - i - 1])
            myRangeList.append(QgsRendererRange(myMin, myMax, mySymbol, myLabel))
        myRenderer = QgsGraduatedSymbolRenderer('', myRangeList)
        myRenderer.setClassificationMethod(QgsClassificationEqualInterval())
        myRenderer.setClassAttribute(cntField)
        self.l.setRenderer(myRenderer)
        return myRenderer

    def lisa_clusters(self, cntField, threshold=None):
        """Categories of the Local Moran's I: High-High, High-Low, Low-High, Low-Low and Not significant.
        Colours of the former utils/styles/LisaCotypes.qml."""
        significance = '' if threshold is None else ' (p ≤ {:g})'.format(threshold)
        classes = [('HH', 'High-High' + significance, QColor(111, 7, 7)),
                   ('HL', 'High-Low' + significance, QColor(230, 142, 139)),
                   ('LH', 'Low-High' + significance, QColor(171, 178, 248)),
                   ('LL', 'Low-Low' + significance, QColor(54, 72, 145)),
                   ('NS', 'Not significant', QColor(230, 230, 230))]
        categories = []
        for value, label, color in classes:
            symbol = QgsSymbol.defaultSymbol(Qgis.GeometryType.Polygon)
            symbol.setColor(color)
            categories.append(QgsRendererCategory(value, symbol, label))
        renderer = QgsCategorizedSymbolRenderer(cntField, categories)
        self.l.setRenderer(renderer)
        return renderer

    def setLabels(self, field, filter=1):
        """Labels with the value of `field`, shown only when it is greater than `filter`.

        Built in code: earlier versions wrote a .qml file into the plugin folder, which fails when the
        plugin is installed in a read-only location and races when two algorithms run at once.
        """
        text_format = QgsTextFormat()
        text_format.setFont(QFont("Arial"))
        text_format.setSize(8)
        text_format.setSizeUnit(Qgis.RenderUnit.Points)
        text_format.setColor(QColor(0, 0, 0))
        buffer_settings = QgsTextBufferSettings()
        buffer_settings.setEnabled(True)
        buffer_settings.setSize(0.8)
        buffer_settings.setSizeUnit(Qgis.RenderUnit.Millimeters)
        buffer_settings.setColor(QColor(255, 255, 255))
        text_format.setBuffer(buffer_settings)

        settings = QgsPalLayerSettings()
        settings.setFormat(text_format)
        settings.fieldName = field
        settings.placement = Qgis.LabelPlacement.OverPoint
        properties = settings.dataDefinedProperties()
        properties.setProperty(QgsPalLayerSettings.Property.Show,
                               QgsProperty.fromExpression('{} > {}'.format(QgsExpression.quotedColumnRef(field), filter)))
        settings.setDataDefinedProperties(properties)

        self.l.setLabeling(QgsVectorLayerSimpleLabeling(settings))
        self.l.setLabelsEnabled(True)
        self.l.triggerRepaint()
