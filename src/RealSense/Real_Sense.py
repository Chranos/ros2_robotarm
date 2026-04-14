## License: Apache 2.0. See LICENSE file in root directory.
## Copyright(c) 2015-2017 Intel Corporation. All Rights Reserved.

###############################################
##      Open CV and Numpy integration        ##
###############################################

import numpy as np
import cv2
import pyrealsense2 as rs
import matplotlib.pyplot as plt
import os
res = os.path.dirname(os.path.dirname(__file__))

class Real_sense():
    def __init__(self, rs):
        # Configure depth and color streams
        self.rs = rs
        self.pipeline = self.rs.pipeline()
        self.config = self.rs.config()

        # Get device product line for setting a supporting resolution
        pipeline_wrapper = self.rs.pipeline_wrapper(self.pipeline)
        pipeline_profile = self.config.resolve(pipeline_wrapper)
        device = pipeline_profile.get_device()
        device_product_line = str(device.get_info(self.rs.camera_info.product_line))

        found_rgb = False
        for s in device.sensors:
            if s.get_info(self.rs.camera_info.name) == 'RGB Camera':
                found_rgb = True
                break
        if not found_rgb:
            print("The demo requires Depth camera with Color sensor")
            exit(0)


    def config_stream_L515(self):
        self.config.enable_stream(self.rs.stream.depth, 320, 240, self.rs.format.z16, 30)  # p[162.459 122.071]  f[228.652 229.188]
        self.config.enable_stream(self.rs.stream.color, 640, 480, self.rs.format.bgr8, 30)
        # config.enable_stream(rs.stream.color, 320, 240, rs.format.bgr8, 30)
        self.cam_def = "Low Ambient Light"
        # self.cam_def = "Max Range"

    def config_stream_L455(self):
        self.config.enable_stream(self.rs.stream.depth, 640, 480, self.rs.format.z16, 30)
        self.config.enable_stream(self.rs.stream.color, 640, 480, self.rs.format.bgr8, 30)
        self.cam_def = "High Density"
        # self.cam_def = "Hand"


    def start_stream(self):
        # Start streaming
        cfg = self.pipeline.start(self.config)
        # align_to = rs.stream.depth
        align_to = self.rs.stream.color
        self.align = self.rs.align(align_to)

        profile = cfg.get_stream(align_to)
        # profile = cfg.get_stream(rs.stream.depth)
        intr = profile.as_video_stream_profile().get_intrinsics()
        print('内参：', intr)

        depth_sensor = cfg.get_device().first_depth_sensor()
        depth_scale = depth_sensor.get_depth_scale()
        print("Depth Scale is: ", depth_scale)

        # range 设置
        depth_sensor = cfg.get_device().first_depth_sensor()
        preset_range = depth_sensor.get_option_range(self.rs.option.visual_preset)
        print('preset:', str(preset_range))
        for i in range(int(preset_range.max)):
            visulpreset = depth_sensor.get_option_value_description(self.rs.option.visual_preset, i)
            print(visulpreset)
            # print(visulpreset)
            if visulpreset == self.cam_def:
            # if visulpreset == "Max Range":
                print('%02d: %s' % (i, visulpreset))
                depth_sensor.set_option(self.rs.option.visual_preset, i)

    def save_frame(self):

        image, depth_image, color_image = None, None, None
        # Wait for a coherent pair of frames: depth and color
        for x in range(5):
            self.pipeline.wait_for_frames()

        while True:
            frame = self.pipeline.wait_for_frames()
            frame = self.align.process(frame)
            depth_frame = frame.get_depth_frame()
            color_frame = frame.get_color_frame()

            if not depth_frame or not color_frame:
                continue

            # Convert images to numpy arrays
            depth_image = np.asanyarray(depth_frame.get_data())
            color_image = np.asanyarray(color_frame.get_data())

            # Apply colormap on depth image (image must be converted to 8-bit per pixel first)
            depth_colormap = cv2.applyColorMap(cv2.convertScaleAbs(depth_image, alpha=0.03), cv2.COLORMAP_JET)

            depth_colormap_dim = depth_colormap.shape
            color_colormap_dim = color_image.shape

            # If depth and color resolutions are different, resize color image to match depth image for display
            if depth_colormap_dim != color_colormap_dim:
                resized_color_image = cv2.resize(color_image, dsize=(depth_colormap_dim[1], depth_colormap_dim[0]),
                                                 interpolation=cv2.INTER_AREA)
                image = np.hstack((resized_color_image, depth_colormap))
                break
            else:
                image = np.hstack((color_image, depth_colormap))
                break

            # # Show images
            # cv2.namedWindow('RealSense', cv2.WINDOW_AUTOSIZE)
            # cv2.imshow('RealSense', images)
            # cv2.waitKey(1)
            # Stop streaming

        self.pipeline.stop()

        return image, depth_image, color_image
    def save_video(self, save_path = "./test.mp4"):
        video_path = save_path
        fps, w, h = 30,  640, 480
        mp4 = cv2.VideoWriter_fourcc(*'mp4v')  # 视频格式
        wr = cv2.VideoWriter(video_path, mp4, fps, (w, h), isColor=True)

        image, depth_image, color_image = None, None, None
        # Wait for a coherent pair of frames: depth and color
        for x in range(5):
            self.pipeline.wait_for_frames()

        print('录制视频请按: s, 保存视频或退出请按：q')
        flag_V = 0

        while True:
                frame = self.pipeline.wait_for_frames()
                frame = self.align.process(frame)
                depth_frame = frame.get_depth_frame()
                color_frame = frame.get_color_frame()

                if not depth_frame or not color_frame:
                    continue

                # Convert images to numpy arrays
                depth_image = np.asanyarray(depth_frame.get_data())
                color_image = np.asanyarray(color_frame.get_data())
                print(color_image.shape)
                # Show images
                cv2.namedWindow('RealSense', cv2.WINDOW_AUTOSIZE)
                cv2.imshow('RealSense', color_image)
                key = cv2.waitKey(1)
                if key & 0xFF == ord('s'):
                    flag_V = 1
                if flag_V == 1:
                    wr.write(color_image)  # 保存RGB图像帧
                    print('...录制视频中...')
                if key & 0xFF == ord('q') or key == 27:
                    cv2.destroyAllWindows()
                    print('...录制结束/直接退出...')
                    break
        wr.release()
        # Stop streaming
        self.pipeline.stop()


if __name__ == '__main__':

    real = Real_sense(rs)
    real.config_stream_L515()
    # real.config_stream_L455()
    real.start_stream()
    # real.save_video("./移动水壶.mp4")


    images, depth_image, color_image = real.save_frame()
    img_dict = {"depth_image": depth_image,"color_image":color_image}

    print(images.shape, depth_image.shape, color_image.shape)
    np.save(res + '/PointCloud/real_data/motors/motor_view5.npy', img_dict)
    cv2.imwrite(res + '/PointCloud/real_data/motors/motor_view5.png', color_image)

    color_image = cv2.cvtColor(color_image, cv2.COLOR_RGB2BGR)
    plt.imshow(color_image)
    plt.show()
