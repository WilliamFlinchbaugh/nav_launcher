#!/usr/bin/env python3
"""Convert common LiDAR PointCloud2 layouts to Autoware PointXYZIRC."""

import numpy as np
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import PointCloud2, PointField


DATATYPES = {
    PointField.INT8: np.dtype('i1'),
    PointField.UINT8: np.dtype('u1'),
    PointField.INT16: np.dtype('i2'),
    PointField.UINT16: np.dtype('u2'),
    PointField.INT32: np.dtype('i4'),
    PointField.UINT32: np.dtype('u4'),
    PointField.FLOAT32: np.dtype('f4'),
    PointField.FLOAT64: np.dtype('f8'),
}

OUTPUT_DTYPE = np.dtype({
    'names': ['x', 'y', 'z', 'intensity', 'return_type', 'channel'],
    'formats': ['f4', 'f4', 'f4', 'u1', 'u1', 'u2'],
    'offsets': [0, 4, 8, 12, 13, 14],
    'itemsize': 16,
})

OUTPUT_FIELDS = [
    PointField(name='x', offset=0, datatype=PointField.FLOAT32, count=1),
    PointField(name='y', offset=4, datatype=PointField.FLOAT32, count=1),
    PointField(name='z', offset=8, datatype=PointField.FLOAT32, count=1),
    PointField(name='intensity', offset=12, datatype=PointField.UINT8, count=1),
    PointField(name='return_type', offset=13, datatype=PointField.UINT8, count=1),
    PointField(name='channel', offset=14, datatype=PointField.UINT16, count=1),
]


def read_field(
    name: str,
    fields: list[PointField],
    data: bytes,
    count: int,
    point_step: int,
) -> np.ndarray | None:
    """Read a named scalar field from a PointCloud2 buffer."""
    field = next((item for item in fields if item.name == name), None)
    if field is None or field.count != 1 or point_step == 0:
        return None

    dtype = DATATYPES.get(field.datatype)
    if dtype is None or field.offset + dtype.itemsize > point_step:
        return None

    # Respect the point stride: each point keeps its own field at a fixed offset.
    view_dtype = np.dtype({
        'names': [name],
        'formats': [dtype],
        'offsets': [field.offset],
        'itemsize': point_step,
    })
    return np.frombuffer(data, dtype=view_dtype, count=count)[name]


class PointCloudXyzircConverter(Node):
    def __init__(self):
        super().__init__('pointcloud_xyzirc_converter')
        self.declare_parameter('input_topic', '/ouster/points')
        self.declare_parameter('output_topic', '/ouster/points_xyzirc')
        self.declare_parameter('intensity_source', 'auto')
        self.declare_parameter('intensity_scale', 0.0)

        input_topic = self.get_parameter('input_topic').get_parameter_value().string_value
        output_topic = self.get_parameter('output_topic').get_parameter_value().string_value
        self._intensity_source = (
            self.get_parameter('intensity_source').get_parameter_value().string_value
        )
        if self._intensity_source not in ('auto', 'intensity', 'reflectivity'):
            self.get_logger().warn(
                f'Unknown intensity_source {self._intensity_source!r}; using auto.'
            )
            self._intensity_source = 'auto'
        self._intensity_scale_override = max(
            0.0, self.get_parameter('intensity_scale').get_parameter_value().double_value
        )
        self._intensity_scale = None
        self._intensity_source_name = None

        self._publisher = self.create_publisher(PointCloud2, output_topic, 10)
        self._subscription = self.create_subscription(
            PointCloud2, input_topic, self.callback, 10
        )

        self.get_logger().info(f'Publishing XYZIRC at {output_topic} from {input_topic}')

    def _select_intensity(self, intensity, reflectivity):
        """Pick the field that best represents a stable 0-255 intensity value."""
        if self._intensity_source == 'reflectivity':
            if reflectivity is None:
                return None, 'reflectivity'
            return reflectivity, 'reflectivity'

        if self._intensity_source == 'auto' and reflectivity is not None:
            finite = reflectivity[np.isfinite(reflectivity)]
            if finite.size > 0 and float(finite.max()) > 0.0:
                # Ouster reflectivity is already a 0-255 calibrated value, while
                # its intensity field is the much wider raw signal.
                return reflectivity, 'reflectivity'

        return intensity, 'intensity'

    def _resolve_intensity_scale(self, values, source_name):
        """Resolve a fixed scale once so repeated frames do not flicker."""
        if self._intensity_scale is not None and self._intensity_source_name == source_name:
            return self._intensity_scale

        if self._intensity_scale_override > 0.0:
            self._intensity_scale = self._intensity_scale_override
        else:
            finite = values[np.isfinite(values)]
            if finite.size == 0:
                return 1.0
            high = float(np.percentile(finite, 99.5))
            if high <= 0.0:
                return 1.0
            if high <= 1.0:
                self._intensity_scale = 255.0
            elif high <= 255.0:
                self._intensity_scale = 1.0
            else:
                self._intensity_scale = 255.0 / high

        self._intensity_source_name = source_name
        self.get_logger().info(
            f'Using {source_name} for XYZIRC intensity with scale '
            f'{self._intensity_scale:.4f}'
        )
        return self._intensity_scale

    def callback(self, message: PointCloud2):
        count = message.width * message.height
        if count == 0 or message.point_step == 0:
            return

        x = read_field('x', message.fields, bytes(message.data), count, message.point_step)
        y = read_field('y', message.fields, bytes(message.data), count, message.point_step)
        z = read_field('z', message.fields, bytes(message.data), count, message.point_step)
        intensity = read_field(
            'intensity', message.fields, bytes(message.data), count, message.point_step
        )
        reflectivity = read_field(
            'reflectivity', message.fields, bytes(message.data), count, message.point_step
        )

        if any(value is None for value in (x, y, z, intensity)):
            self.get_logger().warn(
                f'Skipping point cloud without x/y/z/intensity: '
                f'{[field.name for field in message.fields]}'
            )
            return

        selected_intensity, source_name = self._select_intensity(intensity, reflectivity)
        if selected_intensity is None:
            self.get_logger().warn(
                'Skipping point cloud because the requested intensity field is missing.'
            )
            return

        return_type = read_field(
            'return_type', message.fields, bytes(message.data), count, message.point_step
        )
        channel = read_field(
            'channel', message.fields, bytes(message.data), count, message.point_step
        )
        if channel is None:
            channel = read_field(
                'ring', message.fields, bytes(message.data), count, message.point_step
            )

        converted = np.zeros(count, dtype=OUTPUT_DTYPE)
        converted['x'] = x
        converted['y'] = y
        converted['z'] = z

        scale = self._resolve_intensity_scale(selected_intensity, source_name)
        converted['intensity'] = np.clip(
            np.nan_to_num(
                selected_intensity.astype(np.float32, copy=False),
                nan=0.0,
                posinf=0.0,
                neginf=0.0,
            ) * scale,
            0.0,
            255.0,
        ).astype(np.uint8)

        if return_type is None:
            converted['return_type'].fill(0)
        else:
            converted['return_type'] = return_type.astype(np.uint8)

        if channel is None:
            converted['channel'].fill(0)
        else:
            converted['channel'] = channel.astype(np.uint16)

        output = PointCloud2()
        output.header = message.header
        output.height = message.height
        output.width = message.width
        output.fields = OUTPUT_FIELDS
        output.is_bigendian = False
        output.point_step = 16
        output.row_step = 16 * message.width
        output.data = converted.tobytes()
        output.is_dense = message.is_dense
        self._publisher.publish(output)


def main(args=None):
    rclpy.init(args=args)
    node = PointCloudXyzircConverter()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
