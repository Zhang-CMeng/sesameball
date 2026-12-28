from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen

im = QImage(256, 256, QImage.Format_ARGB32)
im.fill(Qt.transparent)
p = QPainter(im)
p.setRenderHint(QPainter.Antialiasing)
p.setBrush(QColor("#142b3d"))
p.setPen(Qt.NoPen)
p.drawRoundedRect(0, 0, 256, 256, 55, 55)
p.setPen(QPen(QColor("#62e8c4"), 20, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
p.drawPolyline([QPoint(58, 58), QPoint(126, 126), QPoint(58, 194)])
p.setPen(QPen(QColor("white"), 18, Qt.SolidLine, Qt.RoundCap))
p.drawLine(140, 193, 199, 193)
p.end()
assert im.save("icon.ico")
