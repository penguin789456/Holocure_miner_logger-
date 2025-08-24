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

def screenshot_window_with_win32(window_title):
    """Capture screenshot of specified window"""
    hwnd = win32gui.FindWindow(None, window_title)
    if hwnd == 0:
        print(f"Window not found: {window_title}")
        return None

    win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    
    width = right - left
    height = bottom - top

    hwndDC = win32gui.GetWindowDC(hwnd)
    mfcDC = win32ui.CreateDCFromHandle(hwndDC)
    saveDC = mfcDC.CreateCompatibleDC()

    saveBitmap = win32ui.CreateBitmap()
    saveBitmap.CreateCompatibleBitmap(mfcDC, width, height)
    saveDC.SelectObject(saveBitmap)

    windll.user32.PrintWindow(hwnd, saveDC.GetSafeHdc(), 3)

    bmpinfo = saveBitmap.GetInfo()
    bmpstr = saveBitmap.GetBitmapBits(True)

    img = Image.frombuffer(
        'RGB', 
        (bmpinfo['bmWidth'], bmpinfo['bmHeight']),
        bmpstr, 'raw', 'BGRX', 0, 1)

    # Cleanup
    win32gui.DeleteObject(saveBitmap.GetHandle())
    saveDC.DeleteDC()
    mfcDC.DeleteDC()
    win32gui.ReleaseDC(hwnd, hwndDC)

    return img

def detect_bar_template(screenshot, template_path, threshold=0.8):
    """Detect bar.png template in screenshot"""
    if not os.path.exists(template_path):
        print(f"Template file not found: {template_path}")
        return []
    
    # Convert PIL to OpenCV format
    screenshot_cv = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
    template = cv2.imread(template_path, cv2.IMREAD_COLOR)
    
    if template is None:
        print(f"Failed to load template: {template_path}")
        return []
    
    # Template matching
    result = cv2.matchTemplate(screenshot_cv, template, cv2.TM_CCOEFF_NORMED)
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

def save_highest_position_to_config(matches, config_file="config.ini"):
    """Save the highest confidence detection position to config.ini"""
    if not matches:
        return
    
    # Find the match with highest confidence
    highest_match = max(matches, key=lambda x: x['confidence'])
    
    # Create or load config
    config = configparser.ConfigParser()
    if os.path.exists(config_file):
        config.read(config_file)
    
    # Create section if it doesn't exist
    if 'BAR_DETECTION' not in config:
        config['BAR_DETECTION'] = {}
    
    # Save highest confidence position
    config['BAR_DETECTION']['highest_x'] = str(highest_match['x'])
    config['BAR_DETECTION']['highest_y'] = str(highest_match['y'])
    config['BAR_DETECTION']['highest_width'] = str(highest_match['width'])
    config['BAR_DETECTION']['highest_height'] = str(highest_match['height'])
    config['BAR_DETECTION']['highest_confidence'] = str(highest_match['confidence'])
    
    # Write to file
    with open(config_file, 'w') as configfile:
        config.write(configfile)
    
    print(f"Saved highest confidence position to {config_file}: ({highest_match['x']},{highest_match['y']}) with confidence {highest_match['confidence']:.3f}")

def slice_and_save_images(screenshot, matches, output_dir="./deteced"):
    """Slice screenshot based on detected bars and save"""
    Path(output_dir).mkdir(exist_ok=True)
    
    screenshot_cv = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
    
    for i, match in enumerate(matches):
        x, y, w, h = match['x'], match['y'], match['width'], match['height']
        confidence = match['confidence']
        
        # Only save if confidence is higher than 0.75
        if confidence > 0.75:
            # Extract the bar region
            bar_slice = screenshot_cv[y:y+h, x:x+w]
            
            # Save the slice
            filename = f"bar_slice_{i+1}_conf{confidence:.3f}.png"
            output_path = os.path.join(output_dir, filename)
            cv2.imwrite(output_path, bar_slice)
            
            print(f"Saved slice {i+1}: {filename} at ({x},{y}) with confidence {confidence:.3f}")
            
            # Also save a larger context area around the bar
            context_margin = 50
            context_x1 = max(0, x - context_margin)
            context_y1 = max(0, y - context_margin)
            context_x2 = min(screenshot_cv.shape[1], x + w + context_margin)
            context_y2 = min(screenshot_cv.shape[0], y + h + context_margin)
            
            context_slice = screenshot_cv[context_y1:context_y2, context_x1:context_x2]
            context_filename = f"bar_context_{i+1}_conf{confidence:.3f}.png"
            context_path = os.path.join(output_dir, context_filename)
            cv2.imwrite(context_path, context_slice)
            
            print(f"Saved context {i+1}: {context_filename}")
        else:
            print(f"Skipped slice {i+1}: confidence {confidence:.3f} <= 0.75")

def visualize_detections(screenshot, matches, show_image=True):
    """Draw rectangles around detected bars"""
    screenshot_cv = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
    
    for match in matches:
        x, y, w, h = match['x'], match['y'], match['width'], match['height']
        confidence = match['confidence']
        
        # Draw rectangle
        cv2.rectangle(screenshot_cv, (x, y), (x + w, y + h), (0, 255, 0), 2)
        
        # Add confidence text
        text = f"Bar: {confidence:.3f}"
        cv2.putText(screenshot_cv, text, (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    
    if show_image:
        cv2.imshow("Bar Detection Results", screenshot_cv)
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    
    return screenshot_cv

def main():
    window_title = "HoloCure"  # Change this to your target window
    bar_template_path = "./img/bar.png"  # Path to your bar template
    
    print(f"Attempting to capture window: {window_title}")
    
    # Capture screenshot
    screenshot = screenshot_window_with_win32(window_title)
    if screenshot is None:
        print("Failed to capture window")
        return
    
    print(f"Screenshot captured: {screenshot.size}")
    
    # Detect bars
    print("Detecting bars...")
    matches = detect_bar_template(screenshot, bar_template_path, threshold=0.75)
    
    if not matches:
        print("No bars detected")
        return
    
    print(f"Found {len(matches)} bar(s)")
    
    # Save highest confidence position to config
    print("Saving highest confidence position to config...")
    save_highest_position_to_config(matches)
    
    # Slice and save images
    print("Slicing and saving images...")
    slice_and_save_images(screenshot, matches)
    
    # Visualize results
    print("Showing detection results...")
    visualize_detections(screenshot, matches)
    
    print("Test completed successfully!")

if __name__ == "__main__":
    main()