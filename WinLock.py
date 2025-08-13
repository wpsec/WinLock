import os
os.environ["OPENCV_LOG_LEVEL"] = "SILENT"

import sys
import threading
import pystray
from pystray import MenuItem as item, Menu
from PIL import Image
import cv2
from datetime import datetime
import ctypes
import time

# 拍照保存目录（固定到脚本所在目录）
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PHOTO_SAVE_PATH = os.path.join(SCRIPT_DIR, "lock_screen_photos")
os.makedirs(PHOTO_SAVE_PATH, exist_ok=True)
print("[DEBUG] 照片保存目录:", PHOTO_SAVE_PATH)

# 全局摄像头索引
camera_index = 0

# 监听状态
is_listening = False
mouse_listener = None
keyboard_listener = None

# 防止重复触发
triggering = False

# 载入图标
ICON_PATH = os.path.join(SCRIPT_DIR, "icon.ico")
if not os.path.exists(ICON_PATH):
    print("缺少icon.ico文件，请放到脚本目录！")
    sys.exit()
icon_image = Image.open(ICON_PATH)


def get_available_cameras(max_index=5):
    """扫描可用摄像头索引列表"""
    available = []
    for i in range(max_index):
        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
        if cap.isOpened():
            available.append(i)
        cap.release()
    return available


def take_photo():
    """拍照并保存，兼容中文路径"""
    global camera_index
    print(f"[DEBUG] 尝试拍照，使用摄像头索引 {camera_index}")
    try:
        cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            print("[ERROR] 拍照失败：摄像头无法打开")
            return
        # 摄像头预热
        for _ in range(10):
            cap.read()
            time.sleep(0.05)
        ret, frame = cap.read()
        print(f"[DEBUG] 读取结果: ret={ret}, frame is None={frame is None}")
        if ret and frame is not None:
            # 转为RGB并用PIL保存，兼容中文路径
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(frame_rgb)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            photo_path = os.path.join(PHOTO_SAVE_PATH, f"{timestamp}_cam{camera_index}.jpg")
            img.save(photo_path, "JPEG", quality=95)
            print(f"[INFO] 拍照成功，保存至：{photo_path}")
            time.sleep(0.5)  # 确保文件写入完成
        else:
            print("[ERROR] 拍照失败：未读取到图像帧")
    except Exception as e:
        print(f"[ERROR] 拍照异常: {e}")
    finally:
        if 'cap' in locals():
            cap.release()


def lock_screen():
    ctypes.windll.user32.LockWorkStation()


def trigger_lock():
    """执行拍照并锁屏"""
    global triggering
    if triggering:
        return
    triggering = True
    try:
        take_photo()
        time.sleep(1)
        lock_screen()
    finally:
        stop_listening()
        triggering = False


def on_mouse_move(x, y):
    try:
        if is_listening:
            stop_listening()
            trigger_lock()
    except Exception as e:
        print(f"[ERROR] 鼠标事件异常: {e}")


def on_mouse_click(x, y, button, pressed):
    try:
        if is_listening and pressed:
            stop_listening()
            trigger_lock()
    except Exception as e:
        print(f"[ERROR] 鼠标点击异常: {e}")


def on_key_press(key):
    try:
        if is_listening:
            stop_listening()
            trigger_lock()
    except Exception as e:
        print(f"[ERROR] 键盘事件异常: {e}")


def start_listening(icon):
    global is_listening, mouse_listener, keyboard_listener
    if not is_listening:
        is_listening = True
        from pynput import mouse as mouse_mod, keyboard as keyboard_mod
        mouse_listener = mouse_mod.Listener(on_move=on_mouse_move, on_click=on_mouse_click)
        keyboard_listener = keyboard_mod.Listener(on_press=on_key_press)
        mouse_listener.start()
        keyboard_listener.start()
        icon.icon = icon_image
        icon.title = "监听已开启"
        print("[INFO] 监听已开启")


def stop_listening(icon=None):
    global is_listening, mouse_listener, keyboard_listener
    if is_listening:
        is_listening = False
        if mouse_listener:
            mouse_listener.stop()
        if keyboard_listener:
            keyboard_listener.stop()
        if icon:
            icon.title = "监听已关闭"
        print("[INFO] 监听已关闭")


def exit_program(icon):
    stop_listening()
    icon.stop()
    sys.exit()


def change_camera(index, icon):
    global camera_index
    camera_index = index
    print(f"[INFO] 摄像头切换到索引: {index}")
    if icon:
        icon.notify(f"已切换摄像头到索引 {index}", "摄像头切换")


def build_camera_menu(icon):
    cameras = get_available_cameras(5)
    if not cameras:
        return [item("无可用摄像头", None, enabled=False)]
    menu_items = []
    for idx in cameras:
        menu_items.append(
            item(
                f"摄像头 {idx}",
                lambda _, ix=idx: change_camera(ix, icon),
                checked=lambda _, ix=idx: ix == camera_index
            )
        )
    return menu_items


def create_menu(icon):
    camera_menu = Menu(*build_camera_menu(icon))
    return Menu(
        item("开启监听", lambda _: start_listening(icon)),
        item("关闭监听", lambda _: stop_listening(icon)),
        item("摄像头选择", camera_menu),
        item("退出", lambda _: exit_program(icon))
    )


def setup_tray():
    global camera_index
    available = get_available_cameras(5)
    if available:
        camera_index = available[0]
        print(f"[DEBUG] 默认摄像头索引：{camera_index}")
    else:
        print("[ERROR] 未检测到可用摄像头！")
    icon = pystray.Icon("LockGuard", icon_image, "锁屏拍照工具", create_menu(None))
    icon.menu = create_menu(icon)
    icon.run()


if __name__ == "__main__":
    setup_tray()
