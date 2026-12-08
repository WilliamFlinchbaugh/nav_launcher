#!/usr/bin/env python3
"""Convert Autoware DetectedObjects to an RViz-friendly MarkerArray."""


import rclpy
from rclpy.duration import Duration
from rclpy.node import Node
from tf2_geometry_msgs import do_transform_pose
from tf2_ros import Buffer, TransformListener
from visualization_msgs.msg import Marker, MarkerArray

try:
    from autoware_perception_msgs.msg import DetectedObjects, ObjectClassification
except ImportError:  # pragma: no cover - useful when source is checked out before deps
    DetectedObjects = None
    ObjectClassification = None


FALLBACK_CLASSES = [
    'UNKNOWN', 'CAR', 'TRUCK', 'BUS', 'TRAILER',
    'MOTORCYCLE', 'BICYCLE', 'PEDESTRIAN',
    'ANIMAL', 'HAZARD', 'OVER_DRIVABLE', 'UNDER_DRIVABLE',
]

CLASS_COLORS = {
    'UNKNOWN': (0.6, 0.6, 0.6, 0.40),
    'CAR': (0.20, 0.55, 1.00, 0.45),
    'TRUCK': (0.85, 0.35, 0.10, 0.45),
    'BUS': (0.90, 0.20, 0.75, 0.45),
    'TRAILER': (0.95, 0.35, 0.20, 0.45),
    'MOTORCYCLE': (0.35, 0.85, 0.45, 0.45),
    'BICYCLE': (0.30, 0.90, 0.55, 0.45),
    'PEDESTRIAN': (1.00, 0.92, 0.25, 0.45),
}


class DetectedObjectsMarkers(Node):
    def __init__(self):
        super().__init__('detected_objects_markers')
        self.declare_parameter('input_objects', '/perception/object_recognition/detection/objects')
        self.declare_parameter('output_markers', '/perception/detection_markers')

        input_topic = self.get_parameter('input_objects').get_parameter_value().string_value
        output_topic = self.get_parameter('output_markers').get_parameter_value().string_value

        if DetectedObjects is None:
            raise RuntimeError(
                'autoware_perception_msgs is unavailable. Install Autoware CenterPoint '
                'and its dependencies before running the visualization node.'
            )

        self._labels = {
            value: name
            for name, value in vars(ObjectClassification).items()
            if isinstance(value, int) and name.upper() == name
        }
        if not self._labels:
            self._labels = dict(enumerate(FALLBACK_CLASSES))

        self._tf_buffer = Buffer()
        self._tf_listener = TransformListener(self._tf_buffer, self)

        self._publisher = self.create_publisher(MarkerArray, output_topic, 10)
        self._subscription = self.create_subscription(
            DetectedObjects, input_topic, self.detected_objects_callback, 10
        )

        self.get_logger().info(
            f'Publishing Autoware detections from {input_topic} to {output_topic}'
        )

    def detected_objects_callback(self, objects):
        markers = MarkerArray()
        delete_all = Marker()
        delete_all.action = Marker.DELETEALL
        markers.markers.append(delete_all)

        for index, obj in enumerate(objects.objects):
            result = self._extract_pose_and_shape(obj)
            if result is None:
                continue
            raw_pose, dimensions = result
            pose = self._transform_pose_to_base_link(raw_pose, objects.header)
            if pose is None:
                continue
            class_name = 'UNKNOWN'
            probability_text = ''
            result = self._extract_class(obj)
            if result:
                class_name, probability_text = result

            marker = Marker()
            # CenterPoint emits its 3D pose in an ego-frame-like convention that
            # visually aligns with the base_link/ground plane, not os_sensor.
            marker.header.frame_id = 'base_link'
            marker.ns = class_name
            marker.id = index
            marker.type = Marker.CUBE
            marker.action = Marker.ADD
            marker.scale.x = max(dimensions[0], 0.05)
            marker.scale.y = max(dimensions[1], 0.05)
            marker.scale.z = max(dimensions[2], 0.05)
            marker.pose = pose
            # CenterPoint returns the pose as the box center, so shift the
            # RViz cube marker down to its bottom to make the box sit on ground.
            marker.pose.position.z -= marker.scale.z / 2.0
            color = CLASS_COLORS.get(class_name, CLASS_COLORS['UNKNOWN'])
            marker.color.r, marker.color.g, marker.color.b, marker.color.a = color
            marker.lifetime = Duration(seconds=0.2).to_msg()
            markers.markers.append(marker)

            label = Marker()
            label.header = marker.header
            label.ns = class_name + '_labels'
            label.id = index
            label.type = Marker.TEXT_VIEW_FACING
            label.action = Marker.ADD
            label.pose = marker.pose
            label.pose.position.z += marker.scale.z / 2.0 + 0.3
            label.scale.z = 0.2
            label.color.r = 1.0
            label.color.g = 1.0
            label.color.b = 1.0
            label.color.a = 1.0
            label.text = f'{class_name}{probability_text}'
            label.lifetime = Duration(seconds=0.2).to_msg()
            markers.markers.append(label)

        self._publisher.publish(markers)

    def _transform_pose_to_base_link(self, pose, header):
        if header.frame_id == 'base_link':
            return pose
        try:
            transform = self._tf_buffer.lookup_transform(
                'base_link', header.frame_id, header.stamp, Duration(seconds=0.5)
            )
            return do_transform_pose(pose, transform)
        except Exception:
            self.get_logger().warn(
                f'Could not transform detection pose from {header.frame_id} to base_link.'
            )
            return None

    @staticmethod
    def _extract_pose_and_shape(obj):
        kinematics = getattr(obj, 'kinematics', None)
        pose = None
        if kinematics is not None:
            pose_with_covariance = getattr(kinematics, 'pose_with_covariance', None)
            if pose_with_covariance is not None:
                pose = getattr(pose_with_covariance, 'pose', None)
            if pose is None:
                pose = getattr(kinematics, 'pose', None)
        if pose is None:
            pose = getattr(obj, 'pose', None)
            pose = getattr(pose, 'pose', None)
        if pose is None:
            return None

        dimensions = []
        shape = getattr(obj, 'shape', None)
        if shape is not None:
            dimensions_value = getattr(shape, 'dimensions', None)
            if dimensions_value is not None and hasattr(dimensions_value, 'x'):
                dimensions = [
                    getattr(dimensions_value, axis, 0.0) for axis in ('x', 'y', 'z')
                ]
            else:
                dimensions = list(dimensions_value or [])
        if len(dimensions) < 3:
            dimensions = [0.5, 0.5, 0.5]
        return pose, dimensions

    def _extract_class(self, obj):
        semantic = getattr(obj, 'semantic', None)
        classification = []
        if semantic is not None:
            classification = getattr(semantic, 'classification', [])
        if not classification:
            classification = getattr(obj, 'classification', [])
        if not isinstance(classification, (list, tuple)):
            classification = [classification]
        if not classification:
            label_value = getattr(obj, 'label', None)
            if label_value is not None:
                return self._class_name(label_value), ''
            return 'UNKNOWN', ''

        item = classification[0]
        label_value = getattr(item, 'label', None)
        probability = getattr(item, 'probability', None)
        probability_text = f' {probability:.2f}' if probability is not None else ''
        return self._class_name(label_value), probability_text

    def _class_name(self, value):
        if isinstance(value, int):
            name = self._labels.get(value)
            if name:
                return name
        if value:
            return str(value).upper()
        return 'UNKNOWN'


def main(args=None):
    rclpy.init(args=args)
    node = DetectedObjectsMarkers()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
