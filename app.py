import win32gui
import win32ui
from ctypes import windll
from PIL import Image
import win32con
import numpy as np
import cv2
import os
from pathlib import Path
import configparser
from datetime import datetime
import time
import win32api
from ctypes import wintypes, Structure, c_ulong, c_long, c_ushort, c_ubyte, byref

def screenshot_window_with_win32(window_title):
    """Capture screenshot of specified window - can capture hidden windows"""
    # Find target window handle
    hwnd = win32gui.FindWindow(None, window_title)
    if hwnd == 0:
        print(f"Window not found: {window_title}")
        return None, None

    # Don't force window to show - can capture hidden windows
    # win32gui.ShowWindow(hwnd, win32con.SW_SHOW)  # Removed this line

    # Get window boundaries
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    
    # Calculate window width and height
    width = right - left
    height = bottom - top

    # Get window device context
    hwndDC = win32gui.GetWindowDC(hwnd)
    mfcDC = win32ui.CreateDCFromHandle(hwndDC)
    saveDC = mfcDC.CreateCompatibleDC()

    # Create bitmap compatible with window size
    saveBitmap = win32ui.CreateBitmap()
    saveBitmap.CreateCompatibleBitmap(mfcDC, width, height)
    saveDC.SelectObject(saveBitmap)

    # Capture pixels from window device context (works on hidden windows)
    windll.user32.PrintWindow(hwnd, saveDC.GetSafeHdc(), 3)

    # Convert bitmap to image
    bmpinfo = saveBitmap.GetInfo()
    bmpstr = saveBitmap.GetBitmapBits(True)

    img = Image.frombuffer(
        'RGB', 
        (bmpinfo['bmWidth'], bmpinfo['bmHeight']),
        bmpstr, 'raw', 'BGRX', 0, 1)

    # Cleanup resources
    win32gui.DeleteObject(saveBitmap.GetHandle())
    saveDC.DeleteDC()
    mfcDC.DeleteDC()
    win32gui.ReleaseDC(hwnd, hwndDC)

    return img, hwnd

def read_config_settings(config_file="config.ini"):
    """Read window range settings from config.ini - silent mode"""
    config = configparser.ConfigParser()
    
    if not os.path.exists(config_file):
        return None
    
    config.read(config_file)
    
    if 'BAR_DETECTION' not in config:
        return None
    
    try:
        settings = {
            'x': int(config['BAR_DETECTION']['highest_x']),
            'y': int(config['BAR_DETECTION']['highest_y']),
            'width': int(config['BAR_DETECTION']['highest_width']),
            'height': int(config['BAR_DETECTION']['highest_height']),
            'confidence': float(config['BAR_DETECTION']['highest_confidence'])
        }
        
        return settings
        
    except (KeyError, ValueError) as e:
        return None

def crop_window_range(screenshot, settings, margin=50):
    """Crop screenshot to specified window range with margin - silent mode"""
    screenshot_cv = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
    
    # Add larger margin around the detected area to ensure template fits
    x1 = max(0, settings['x'] - margin)
    y1 = max(0, settings['y'] - margin)
    x2 = min(screenshot_cv.shape[1], settings['x'] + settings['width'] + margin)
    y2 = min(screenshot_cv.shape[0], settings['y'] + settings['height'] + margin)
    
    cropped = screenshot_cv[y1:y2, x1:x2]
    
    return cropped, (x1, y1)

def detect_barspace_template(cropped_image, template_path, threshold=0.75):
    """Detect barspace.png template in cropped image - silent mode"""
    if not os.path.exists(template_path):
        return []
    
    template = cv2.imread(template_path, cv2.IMREAD_COLOR)
    
    if template is None:
        return []
    
    # Check image and template dimensions
    img_h, img_w = cropped_image.shape[:2]
    templ_h, templ_w = template.shape[:2]
    
    # Validate template is smaller than image
    if templ_w > img_w or templ_h > img_h:
        return []
    
    # Additional safety check for OpenCV requirements
    if img_h < templ_h or img_w < templ_w:
        return []
    
    try:
        # Template matching
        result = cv2.matchTemplate(cropped_image, template, cv2.TM_CCOEFF_NORMED)
        locations = np.where(result >= threshold)
        
        matches = []
        h, w = template.shape[:2]
        
        for pt in zip(*locations[::-1]):
            matches.append({
                'x': pt[0],
                'y': pt[1],
                'width': w,
                'height': h,
                'confidence': result[pt[1], pt[0]]
            })
        
        return matches
        
    except cv2.error as e:
        return []

def save_high_confidence_detection(cropped_image, matches, crop_offset, run_number, output_dir="./img"):
    """Save only detections with confidence > 0.97 to ./img as detected.png"""
    if not matches:
        return False, 0.0
    
    # Check if cropped image is valid
    if cropped_image is None or cropped_image.size == 0:
        return False, 0.0
    
    # Find the match with highest confidence
    best_match = max(matches, key=lambda x: x['confidence'])
    x, y, w, h = best_match['x'], best_match['y'], best_match['width'], best_match['height']
    confidence = best_match['confidence']
    
    # Only save if confidence > 0.9 (silent check)
    if confidence <= 0.9:
        return False, confidence
    
    # Validate slice coordinates
    if y + h > cropped_image.shape[0] or x + w > cropped_image.shape[1] or x < 0 or y < 0:
        return False, confidence
    
    # Extract the barspace region
    barspace_slice = cropped_image[y:y+h, x:x+w]
    
    # Check if slice is valid
    if barspace_slice.size == 0:
        return False, confidence
    
    Path(output_dir).mkdir(exist_ok=True)
    
    # Always use same filename - will replace previous detection
    filename = "detected.png"
    output_path = os.path.join(output_dir, filename)
    
    try:
        success = cv2.imwrite(output_path, barspace_slice)
        if success:
            print(f"  Saved: {filename} (confidence: {confidence:.3f})")
            return True, confidence
        else:
            return False, confidence
    except Exception as e:
        return False, confidence

# Define structures for SendInput
class POINT(Structure):
    _fields_ = [("x", c_long), ("y", c_long)]

class KEYBDINPUT(Structure):
    _fields_ = [("wVk", c_ushort),
                ("wScan", c_ushort),
                ("dwFlags", c_ulong),
                ("time", c_ulong),
                ("dwExtraInfo", wintypes.PULONG)]

class INPUT(Structure):
    _fields_ = [("type", c_ulong),
                ("ki", KEYBDINPUT)]

def send_space_key_to_window(hwnd):
    """Send space key using HoloCure method - instant PostMessage"""
    try:
        # Send directly without any window activation (HoloCure method)
        win32gui.PostMessage(hwnd, win32con.WM_KEYDOWN, 0x20, 0)
        time.sleep(0.033)  # 33ms like the C# HoloCure bot
        win32gui.PostMessage(hwnd, win32con.WM_KEYUP, 0x20, 0)
        
        print("  Space sent (instant)")
        return True
        
    except Exception as e:
        print(f"  PostMessage failed: {e}")
        return False

def visualize_detection(cropped_image, matches, show_image=True):
    """Visualize barspace detections"""
    display_image = cropped_image.copy()
    
    for match in matches:
        x, y, w, h = match['x'], match['y'], match['width'], match['height']
        confidence = match['confidence']
        
        # Draw rectangle
        cv2.rectangle(display_image, (x, y), (x + w, y + h), (0, 255, 0), 2)
        
        # Add confidence text
        text = f"Barspace: {confidence:.3f}"
        cv2.putText(display_image, text, (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    
    if show_image:
        cv2.imshow("Barspace Detection Results", display_image)
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    
    return display_image

def run_continuous_detection():
    """Run continuous detection loop"""
    window_title = "HoloCure"
    barspace_template_path = "./img/barspace.png"
    config_file = "config.ini"
    
    detection_count = 0
    
    print("=== Continuous Barspace Detection Started ===")
    print("Only showing messages for confidence > 0.9")
    print("Press Ctrl+C to stop\n")
    
    while True:
        try:
            detection_count += 1
            
            # Read config settings silently
            settings = read_config_settings(config_file)
            if settings is None:
                continue
            
            # Capture screenshot and get window handle
            screenshot, hwnd = screenshot_window_with_win32(window_title)
            if screenshot is None:
                continue
            
            # Crop to window range
            cropped_image, crop_offset = crop_window_range(screenshot, settings)
            
            # Detect barspace
            matches = detect_barspace_template(cropped_image, barspace_template_path)
            
            if not matches:
                continue
            
            # Get best confidence for checking
            best_match = max(matches, key=lambda x: x['confidence'])
            best_confidence = best_match['confidence']
            
            # Only log and take action if confidence > 0.9
            if best_confidence > 0.9:
                print(f"[{detection_count}] High confidence: {best_confidence:.3f}")
                
                # Send space key IMMEDIATELY - before saving
                if hwnd:
                    send_space_key_to_window(hwnd)
                else:
                    print("  No window handle for key sending")
                
                # Save high confidence detection after key is sent
                save_success, _ = save_high_confidence_detection(cropped_image, matches, crop_offset, detection_count)
            
            # Small delay between detections
            time.sleep(0.01)
            
        except KeyboardInterrupt:
            print(f"\n=== Detection Stopped ===")
            print(f"Total detections processed: {detection_count}")
            break
        except Exception as e:
            # Silent error handling - don't spam console
            continue

def main():
    run_continuous_detection()

if __name__ == "__main__":
    main()