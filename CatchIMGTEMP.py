import win32gui
import win32ui
from ctypes import windll
from PIL import Image
import win32con
import numpy as np
import cv2

def screenshot_window_with_win32(window_title):
    # 查找目標視窗句柄
    hwnd = win32gui.FindWindow(None, window_title)
    if hwnd == 0:
        print(f"找不到視窗: {window_title}")
        return None

    # 確保視窗顯示
    win32gui.ShowWindow(hwnd, win32con.SW_SHOW)

    # 獲取視窗的邊界
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    
    # 計算視窗寬度與高度
    width = right - left
    height = bottom - top

    # 獲取視窗設備上下文
    hwndDC = win32gui.GetWindowDC(hwnd)
    mfcDC = win32ui.CreateDCFromHandle(hwndDC)
    saveDC = mfcDC.CreateCompatibleDC()

    # 建立與視窗大小相容的位圖
    saveBitmap = win32ui.CreateBitmap()
    saveBitmap.CreateCompatibleBitmap(mfcDC, width, height)
    saveDC.SelectObject(saveBitmap)

    # 從視窗設備上下文擷取像素
    windll.user32.PrintWindow(hwnd, saveDC.GetSafeHdc(), 3)

    # 將位圖轉換為圖片
    bmpinfo = saveBitmap.GetInfo()
    bmpstr = saveBitmap.GetBitmapBits(True)

    img = Image.frombuffer(
        'RGB', 
        (bmpinfo['bmWidth'], bmpinfo['bmHeight']),
        bmpstr, 'raw', 'BGRX', 0, 1)

    # 清理資源
    win32gui.DeleteObject(saveBitmap.GetHandle())
    saveDC.DeleteDC()
    mfcDC.DeleteDC()
    win32gui.ReleaseDC(hwnd, hwndDC)

    return img

img_cv2 = np.array(screenshot_window_with_win32("HoloCure"))

# 如果 img 是 BGRX 顏色格式，轉換為 BGR 格式
# img_cv2_bgr = cv2.cvtColor(img_cv2, cv2.COLOR_BGRA2BGR)

# 如果你想將 BGR 轉換為 RGB 格式
img_cv2_rgb = cv2.cvtColor(img_cv2, cv2.COLOR_BGR2RGB)

# 顯示圖像
cv2.imshow("Converted Image", img_cv2_rgb)
cv2.waitKey(0)
cv2.destroyAllWindows()

