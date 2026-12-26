"""Cached, multi-resolution Qt icons for Navigator node classifications."""

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPixmap

from node_classification import NavigatorNode, NodeType, classifyNode


_FILE_STYLES = {
    NodeType.PDF: ("#c62828", "PDF"),
    NodeType.XML: ("#526b96", "<>"),
    NodeType.SPL: ("#6b408e", "SPL"),
    NodeType.EMAIL: ("#526b96", ""),
    NodeType.WORD: ("#2457a6", "W"),
    NodeType.EXCEL: ("#217346", "X"),
    NodeType.POWERPOINT: ("#c4512b", "P"),
    NodeType.IMAGE: ("#42795c", ""),
    NodeType.ZIP: ("#8a682c", ""),
    NodeType.UNKNOWN: ("#606060", ""),
}


def _fill_polygon(
    painter: QPainter, color: str, points: tuple[tuple[float, float], ...],
) -> None:
    path = QPainterPath()
    path.moveTo(*points[0])
    for point in points[1:]:
        path.lineTo(*point)
    path.closeSubpath()
    painter.fillPath(path, QColor(color))


def _draw_node(painter: QPainter, node_type: NodeType) -> None:
    if node_type in (NodeType.ECTD_FOLDER, NodeType.FOLDER, NodeType.PLANNED_FOLDER, NodeType.ESTAR_FOLDER):
        outline, back, front = (
            ("#96701b", "#e9b844", "#ffd56a")
            if node_type == NodeType.ECTD_FOLDER
            else (("#28613b", "#529b61", "#83c98e")
                  if node_type == NodeType.ESTAR_FOLDER
                  else (("#2457a6", "#5b91d2", "#89b9eb")
                  if node_type == NodeType.PLANNED_FOLDER
                  else ("#62676c", "#92979c", "#b9bdc1")))
        )
        painter.setPen(QColor(outline))
        painter.setBrush(QColor(back))
        painter.drawPath(_folder_path())
        painter.setBrush(QColor(front))
        painter.drawRoundedRect(QRectF(1, 6, 14, 8), 1, 1)
        return

    color, label = _FILE_STYLES[node_type]
    painter.setPen(QColor(color))
    painter.setBrush(QColor("#ffffff"))
    page = QPainterPath()
    page.moveTo(3, 1)
    for point in ((10, 1), (14, 5), (14, 15), (3, 15)):
        page.lineTo(*point)
    page.closeSubpath()
    painter.drawPath(page)
    painter.drawLine(10, 1, 10, 5)
    painter.drawLine(10, 5, 14, 5)

    if label:
        painter.fillRect(QRectF(1, 7, 13, 7), QColor(color))
        font = QFont()
        font.setPixelSize(5 if node_type in (NodeType.PDF, NodeType.SPL) else 7)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(QRectF(1, 7, 13, 7), Qt.AlignmentFlag.AlignCenter, label)
    elif node_type == NodeType.EMAIL:
        painter.setBrush(QColor("#e5edf7"))
        painter.drawRect(QRectF(1, 7, 14, 7))
        painter.drawLine(1, 7, 8, 11)
        painter.drawLine(8, 11, 15, 7)
    elif node_type == NodeType.IMAGE:
        painter.setBrush(QColor("#e7f1e9"))
        painter.drawRect(QRectF(4, 7, 9, 6))
        painter.setBrush(QColor(color))
        painter.drawEllipse(QPointF(11, 8.5), 0.8, 0.8)
        _fill_polygon(painter, color, ((4, 13), (7, 9), (9, 12), (11, 10), (13, 13)))
    elif node_type == NodeType.ZIP:
        for row in range(3, 11, 2):
            painter.fillRect(QRectF(7, row, 2, 1), QColor(color))
            painter.fillRect(QRectF(9, row + 1, 2, 1), QColor(color))
        painter.setBrush(QColor("#f3dfab"))
        painter.drawRect(QRectF(7, 11, 3, 3))
    else:
        painter.drawLine(5, 8, 12, 8)
        painter.drawLine(5, 10, 12, 10)
        painter.drawLine(5, 12, 10, 12)


def _folder_path() -> QPainterPath:
    path = QPainterPath()
    path.moveTo(1, 4)
    for point in ((1, 2), (6, 2), (8, 4), (14, 4), (14, 13), (1, 13)):
        path.lineTo(*point)
    path.closeSubpath()
    return path


@lru_cache(maxsize=len(NodeType))
def _icon_for_type(node_type: NodeType) -> QIcon:
    icon = QIcon()
    for size in (16, 20, 24, 32, 48):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(size / 16, size / 16)
        _draw_node(painter, node_type)
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def getNodeIcon(node: NavigatorNode) -> QIcon:
    return _icon_for_type(classifyNode(node))


@lru_cache(maxsize=len(NodeType))
def _dms_icon_for_type(node_type: NodeType) -> QIcon:
    icon = QIcon()
    for size in (16, 20, 24, 32, 48):
        gap = max(1, round(size / 8))
        pixmap = QPixmap(2 * size + gap, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.save()
        painter.scale(size / 16, size / 16)
        painter.setPen(QColor("#1a5d9c"))
        painter.setBrush(QColor("#579bd3"))
        body = QPainterPath()
        body.moveTo(2, 4)
        body.lineTo(2, 12)
        body.cubicTo(2, 15, 14, 15, 14, 12)
        body.lineTo(14, 4)
        body.closeSubpath()
        painter.drawPath(body)
        painter.drawArc(QRectF(2, 6, 12, 4), 180 * 16, 180 * 16)
        painter.drawArc(QRectF(2, 9, 12, 4), 180 * 16, 180 * 16)
        painter.setBrush(QColor("#add5f2"))
        painter.drawEllipse(QRectF(2, 2, 12, 4))
        painter.restore()
        painter.drawPixmap(size + gap, 0, _icon_for_type(node_type).pixmap(size, size))
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def getDmsDocumentIcon(node: NavigatorNode) -> QIcon:
    return _dms_icon_for_type(classifyNode(node))
