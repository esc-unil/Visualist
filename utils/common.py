# -*- coding: utf-8 -*-
"""
Small helpers shared by the Visualist algorithms (QGIS 3.44 LTR and QGIS 4).
"""

import math

from qgis.PyQt.QtCore import QVariant
from qgis.core import QgsPointXY, QgsGeometry


def is_null(value):
    """True for Python None and for the NULL attribute value of QGIS (QVariant() in QGIS 3)."""
    if value is None:
        return True
    if isinstance(value, QVariant):
        return value.isNull()
    return False


def first_point(geometry):
    """Point of a point or multipoint geometry (first part of a multipoint), or None if empty."""
    if geometry is None or geometry.isNull() or geometry.isEmpty():
        return None
    if geometry.isMultipart():
        part = geometry.constGet().geometryN(0)
        return QgsPointXY(part.x(), part.y()) if part is not None else None
    return geometry.asPoint()


def part_count(geometry):
    if geometry is None or geometry.isNull():
        return 0
    return geometry.constGet().partCount()


def random_mean_distance(source):
    """Expected mean nearest neighbour distance of a random distribution: 0.5 * sqrt(A / n)."""
    ext = source.sourceExtent()
    n = source.featureCount()
    area = ext.height() * ext.width()
    if n <= 0 or area <= 0 or ext.isNull():
        return 0
    return int(round(0.5 * math.sqrt(area / n)))


def point_geometry(point):
    return QgsGeometry.fromPointXY(QgsPointXY(point))
