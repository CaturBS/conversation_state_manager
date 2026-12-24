import 'dart:math' as math;
import 'package:material_ui/material_ui.dart';
import 'package:graphview/GraphView.dart';

class LeftAnchoredCircleAlgorithm extends CircleLayoutAlgorithm {
  final Node targetNode;

  LeftAnchoredCircleAlgorithm(
      super.config,
      super.renderer, {
        required this.targetNode,
      });

  @override
  Size run(Graph? graph, double shiftX, double shiftY) {
    final size = super.run(graph, shiftX, shiftY);
    if (graph == null || graph.nodes.isEmpty) return size;

    // 1. Cari titik tengah (centroid) dari seluruh node
    double minX = double.infinity, maxX = -double.infinity;
    double minY = double.infinity, maxY = -double.infinity;

    for (final node in graph.nodes) {
      final cx = node.x + node.width / 2;
      final cy = node.y + node.height / 2;
      minX = math.min(minX, cx);
      maxX = math.max(maxX, cx);
      minY = math.min(minY, cy);
      maxY = math.max(maxY, cy);
    }

    final center = Offset((minX + maxX) / 2, (minY + maxY) / 2);

    // 2. Hitung sudut targetNode saat ini terhadap titik pusat
    final targetCenter = Offset(
      targetNode.x + targetNode.width / 2,
      targetNode.y + targetNode.height / 2,
    );
    final currentAngle = math.atan2(
      targetCenter.dy - center.dy,
      targetCenter.dx - center.dx,
    );

    // 3. Sudut paling kiri adalah pi radian (180 derajat / arah jam 9)
    final deltaAngle = math.pi - currentAngle;
    final cosA = math.cos(deltaAngle);
    final sinA = math.sin(deltaAngle);

    // 4. Rotasikan semua node sebesar deltaAngle
    for (final node in graph.nodes) {
      final dx = (node.x + node.width / 2) - center.dx;
      final dy = (node.y + node.height / 2) - center.dy;

      final rotatedX = center.dx + (dx * cosA - dy * sinA);
      final rotatedY = center.dy + (dx * sinA + dy * cosA);

      node.x = rotatedX - node.width / 2;
      node.y = rotatedY - node.height / 2;
    }

    return size;
  }
}
