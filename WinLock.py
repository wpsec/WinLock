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
import tkinter as tk
from tkinter import messagebox
from pynput import keyboard as keyboard_mod

# ----------------- 配置 -----------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PHOTO_SAVE_PATH = os.path.join(SCRIPT_DIR, "lock_screen_photos")
os.makedirs(PHOTO_SAVE_PATH, exist_ok=True)
print("[DEBUG] 照片保存目录:", PHOTO_SAVE_PATH)

camera_index = 0
is_listening = False
mouse_listener = None
keyboard_listener = None
triggering = False

# 默认快捷键（全部小写）
current_hotkey = "<ctrl>+<shift>+l"
hotkey_listener = None

# ----------------- 图标 -----------------
ICON_OFF_PATH = os.path.join(SCRIPT_DIR, "icon_off.ico")
ICON_ON_PATH = os.path.join(SCRIPT_DIR, "icon_on.ico")
if not os.path.exists(ICON_OFF_PATH) or not os.path.exists(ICON_ON_PATH):
    print("缺少icon_off.ico或icon_on.ico，请放到脚本目录！")
    sys.exit()
icon_off_image = Image.open(ICON_OFF_PATH)
icon_on_image = Image.open(ICON_ON_PATH)

tray_icon = None  # 全局托盘对象

# ----------------- 摄像头和拍照 -----------------
def get_available_cameras(max_index=5):
    available = []
    for i in range(max_index):
        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
        if cap.isOpened():
            available.append(i)
        cap.release()
    return available

def take_photo():
    global camera_index
    try:
        cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            print("[ERROR] 摄像头无法打开")
            return
        for _ in range(10):
            cap.read()
            time.sleep(0.05)
        ret, frame = cap.read()
        print(f"[DEBUG] 读取结果: ret={ret}, frame is None={frame is None}")
        if ret and frame is not None:
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(frame_rgb)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            photo_path = os.path.join(PHOTO_SAVE_PATH, f"{timestamp}_cam{camera_index}.jpg")
            img.save(photo_path, "JPEG", quality=95)
            print(f"[INFO] 拍照成功，保存至：{photo_path}")
            time.sleep(0.5)
        else:
            print("[ERROR] 未读取到图像帧")
    except Exception as e:
        print(f"[ERROR] 拍照异常: {e}")
    finally:
        if 'cap' in locals():
            cap.release()

# ----------------- 锁屏 -----------------
def lock_screen():
    ctypes.windll.user32.LockWorkStation()

def trigger_lock():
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

# ----------------- 鼠标键盘监听 -----------------
def on_mouse_move(x, y):
    if is_listening:
        stop_listening()
        trigger_lock()

def on_mouse_click(x, y, button, pressed):
    if is_listening and pressed:
        stop_listening()
        trigger_lock()

def on_key_press(key):
    if is_listening:
        stop_listening()
        trigger_lock()

def refresh_icon(image, title=None):
    """使用内部方法强制刷新托盘图标"""
    global tray_icon
    if tray_icon:
        tray_icon._icon = image
        if title:
            tray_icon.title = title
        tray_icon._update_icon()

def start_listening(icon=None):
    global is_listening, mouse_listener, keyboard_listener
    if not is_listening:
        is_listening = True
        from pynput import mouse as mouse_mod
        mouse_listener = mouse_mod.Listener(on_move=on_mouse_move, on_click=on_mouse_click)
        keyboard_listener = keyboard_mod.Listener(on_press=on_key_press)
        mouse_listener.start()
        keyboard_listener.start()
        refresh_icon(icon_on_image, "监听已开启")
        print("[INFO] 监听已开启")

def stop_listening(icon=None):
    global is_listening, mouse_listener, keyboard_listener
    if is_listening:
        is_listening = False
        if mouse_listener:
            mouse_listener.stop()
        if keyboard_listener:
            keyboard_listener.stop()
        refresh_icon(icon_off_image, "监听已关闭")
        print("[INFO] 监听已关闭")

# ----------------- 快捷键监听 -----------------
def toggle_listening():
    if is_listening:
        stop_listening()
    else:
        start_listening()

def start_hotkey_listener():
    global hotkey_listener, current_hotkey
    if hotkey_listener:
        return
    hotkey_listener = keyboard_mod.GlobalHotKeys({current_hotkey: toggle_listening})
    hotkey_listener.start()
    print(f"[INFO] 全局快捷键监听已启动，当前快捷键: {current_hotkey}")

def stop_hotkey_listener():
    global hotkey_listener
    if hotkey_listener:
        hotkey_listener.stop()
        hotkey_listener = None
        print("[INFO] 全局快捷键监听已停止")

def set_hotkey_by_press(icon):
    global current_hotkey
    stop_hotkey_listener()

    def listen_keys():
        pressed_keys = set()
        finished = threading.Event()

        def on_press(key):
            pressed_keys.add(key)

        def on_release(key):
            if pressed_keys:
                combo_str = '+'.join(
                    f'<{k.name.lower()}>' if hasattr(k, 'name') else f'{k.char.lower()}'
                    for k in pressed_keys
                )
                pressed_keys.clear()
                listener.stop()
                apply_new_hotkey(combo_str)
                finished.set()

        def apply_new_hotkey(combo_str):
            global current_hotkey
            current_hotkey = combo_str
            start_hotkey_listener()
            print(f"[INFO] 新快捷键已设置: {current_hotkey}")
            if icon:
                icon.notify(f"快捷键已设置为 {current_hotkey}", "快捷键更新")

        listener = keyboard_mod.Listener(on_press=on_press, on_release=on_release)
        listener.start()

        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo("设置快捷键", "请按下你想要设置的组合键，然后松开。")
        root.destroy()

        finished.wait()

    threading.Thread(target=listen_keys, daemon=True).start()

# ----------------- 托盘菜单 -----------------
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
        item("设置快捷键", lambda _: set_hotkey_by_press(icon)),
        item("退出", lambda _: exit_program(icon))
    )

def exit_program(icon):
    stop_listening()
    stop_hotkey_listener()
    icon.stop()
    sys.exit()

# ----------------- 启动托盘 -----------------
def setup_tray():
    global camera_index, tray_icon
    available = get_available_cameras(5)
    if available:
        camera_index = available[0]
        print(f"[DEBUG] 默认摄像头索引：{camera_index}")
    else:
        print("[ERROR] 未检测到可用摄像头！")
    start_hotkey_listener()
    tray_icon = pystray.Icon("LockGuard", icon_off_image, "锁屏拍照工具", create_menu(None))
    tray_icon.menu = create_menu(tray_icon)
    tray_icon.run()

if __name__ == "__main__":
    setup_tray()
