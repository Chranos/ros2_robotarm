import pyrealsense2 as rs
import cv2
import numpy as np
import time
import os
import sys
from RealSense.Real_Sense import Real_sense

# check相机是不是进来了
rs_config = rs.config()
connect_device = []
for d in rs.context().devices:
    print('Found device: ',
          d.get_info(rs.camera_info.name), ' ',
          d.get_info(rs.camera_info.serial_number))
    if d.get_info(rs.camera_info.name).lower() != 'platform camera':
        connect_device.append([d.get_info(rs.camera_info.name), d.get_info(rs.camera_info.serial_number)])

print(connect_device)
for key, value in connect_device:
    if key == "Intel RealSense D455":
        RS = Real_sense(rs)
        rs_config.enable_device(value)
        RS.config = rs_config
        RS.config_stream_L455()
        RS.start_stream()
        images, depth_image, color_image = RS.save_frame()
        img_dict = {"depth_image": depth_image,"color_image":color_image}
        print(images.shape, depth_image.shape, color_image.shape)
        np.save(f'PointCloud/real_data/fens/D455_{value}_mix_1.npy', img_dict)
        # np.save(f'PointCloud/for_paper/mouse_view1.npy', img_dict)
        # cooker
        import matplotlib.pyplot as plt

        plt.imshow(images)
        plt.show()
    if key == "Intel RealSense L515":
        RS = Real_sense(rs)
        rs_config.enable_device(value)
        RS.config = rs_config
        RS.config_stream_L515()
        RS.start_stream()
        images, depth_image, color_image = RS.save_frame()
        img_dict = {"depth_image": depth_image,"color_image":color_image}
        print(images.shape, depth_image.shape, color_image.shape)
        np.save(f'PointCloud/real_data/fens/L515_{value}.npy', img_dict)
        # np.save(f'PointCloud/for_paper/door_view3.npy', img_dict)
        import matplotlib.pyplot as plt

        plt.imshow(images)
        plt.show()

    print(key,value)
