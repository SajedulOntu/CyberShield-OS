"""Small original vector-like icons rendered by Qt; no external asset dependencies."""
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

def glyph(name, color="#9cb4c8", size=20):
    pix=QPixmap(size*2,size*2); pix.fill(Qt.GlobalColor.transparent)
    p=QPainter(pix); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size*2/24,size*2/24)
    pen=QPen(QColor(color),1.65); pen.setCapStyle(Qt.PenCapStyle.RoundCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    def line(*points):
        path=QPainterPath(QPointF(*points[0]))
        for point in points[1:]: path.lineTo(QPointF(*point))
        p.drawPath(path)
    def rect(x,y,w,h,r=2):p.drawRoundedRect(QRectF(x,y,w,h),r,r)
    def circle(x,y,r=2):p.drawEllipse(QPointF(x,y),r,r)
    if name=="shield":
        line((12,2),(21,6),(20,14),(17,18),(12,22),(7,18),(4,14),(3,6),(12,2))
        line((7,12),(10.5,15.5),(17,9))
    elif name=="overview":
        rect(3,3,8,8);rect(13,3,8,8);rect(3,13,8,8);rect(13,13,8,8)
    elif name=="process":
        rect(8,2,8,6);rect(2,16,8,6);rect(14,16,8,6)
        line((12,8),(12,12),(6,12),(6,16));line((12,12),(18,12),(18,16))
    elif name=="terminal":
        rect(2,4,20,16,3);line((6,8),(10,12),(6,16));line((13,16),(18,16))
    elif name=="optimize":
        line((3,19),(3,5));line((3,19),(21,19));line((6,15),(10,11),(14,13),(21,5));line((17,5),(21,5),(21,9))
    elif name=="research":
        line((9,3),(15,3));line((10,3),(10,10),(4,19),(4,21),(20,21),(20,19),(14,10),(14,3));line((7,15),(17,15))
    elif name=="cpu":
        rect(6,6,12,12);rect(9,9,6,6,1)
        for i in (8,12,16):line((i,2),(i,6));line((i,18),(i,22));line((2,i),(6,i));line((18,i),(22,i))
    elif name=="memory":
        rect(2,6,20,12);line((5,18),(5,21));line((9,18),(9,21));line((15,18),(15,21));line((19,18),(19,21))
        for x in (5,10,15):rect(x,9,3,5,0.8)
    elif name=="lock":
        rect(4,10,16,11);p.drawArc(QRectF(7,3,10,13),0,180*16);circle(12,15,1);line((12,16),(12,18))
    elif name=="activity":
        line((2,12),(6,12),(9,4),(14,20),(17,12),(22,12))
    elif name=="events":
        line((12,3),(22,20),(2,20),(12,3));line((12,9),(12,14));circle(12,17,0.7)
    elif name=="cloud":
        path=QPainterPath(QPointF(6,19));path.cubicTo(0,19,0,11,6,10);path.cubicTo(7,1,18,2,19,10);path.cubicTo(24,10,24,19,19,19);path.lineTo(6,19);p.drawPath(path)
    elif name=="drive":
        rect(3,4,18,16);line((3,14),(21,14));circle(17,17,1);line((7,17),(11,17))
    p.end();pix.setDevicePixelRatio(2);return pix

def icon(name,color="#9cb4c8",size=20):
    return QIcon(glyph(name,color,size))
