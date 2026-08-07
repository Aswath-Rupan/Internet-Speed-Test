# Internet Speed Meter

A premium, modern desktop widget built with Python and Tkinter to monitor internet download speeds, upload speeds, and ping latency in real-time. It features an animated circular gauge, a compact HUD mode, custom themes, smart connectivity diagnostics, and CSV session logging.

---

## 🛠 Features

* **Animated Circular Gauge**: Visualizes real-time speed transitions with a smooth-rendering needle and color-coded velocity zones.
* **Compact HUD Mode**: Switch to a tiny, screen-efficient bar that stays pinned to the top/corner of your desktop.
* **Theme Customization**: Beautiful Dark Mode (default) and Light Mode to fit your desktop aesthetic.
* **Configurable Refresh Intervals**: Pick how often speed tests run automatically (from 30 seconds up to 15 minutes).
* **Auto-Test Pause & Resume**: Pause the automatic testing schedule anytime to save bandwidth, and resume it whenever you wish.
* **Smart Connection Diagnostics**: Distinguishes between being completely disconnected, having Wi-Fi but no internet access, and successful online checks.
* **TCP Socket Ping Fallback**: Automatically falls back to TCP handshakes to public DNS servers if ICMP/ping utility measurements fail or report anomalous latency.
* **Session Logging & CSV Export**: Automatically records tests to a CSV file (up to 1,000 entries) and allows instant exports of the current session.
* **Interactive Averages Card**: Adjust the number of historical readings used to calculate average metrics (5, 10, 30, 60, or all session readings) by clicking the averages display.

---

## 📁 File Structure & Architecture

The application follows a clean, component-based modular structure:

```
Internet-Speed-Test/
├── speed_widget_app.py   # Main controller, wires GUI components and manages threads
├── gauge.py              # Custom Tkinter Canvas circular gauge speedometer component
├── compact_bar.py        # Custom minimal HUD progress bar layout for Compact Mode
├── speed_test_logic.py   # Core engine executing speedtest-cli and progress trackers
├── network_utils.py      # Connectivity diagnostics and status checks
├── session_logger.py     # Writes and exports timestamped CSV data records (retains 1000 items)
├── theme.py              # Style tokens, colors, and layout dimensions for Dark/Light themes
├── tooltip.py            # Custom hover tooltips helper utility
├── models.py             # Shared data schemas (Phase, Reading)
├── .gitignore            # Excludes logs, envs, and pyc caches
├── LICENSE               # MIT License info
└── README.md             # This documentation
```

---

## 📦 Requirements

* **Python 3.7+**
* **Tkinter** (usually comes pre-installed with Python on Windows/macOS)
* **speedtest-cli** Python library

Install the dependencies:
```bash
pip install speedtest-cli
```

---

## 🚀 How to Run

Run the main application file:
```bash
python speed_widget_app.py
```

---

## ⚙️ Detailed Usage

### Compact Mode
Click the **Compact Mode** button or toggle the window sizing to shrink the meter to a slim horizontal bar. In compact mode, only essential stats (Download, Upload, Ping) are displayed. Double-click the bar or click the maximize button to expand back to the main view.

### Dark / Light Mode
Use the theme toggle button in the main interface to switch color schemes dynamically without restarting the application.

### Pausing Auto-Tests
* Click the **⏸ Pause** button in the main button panel to stop the automatic interval refresh. The button text changes to **▶ Resume** and status bar confirms the pause.
* While in Compact Mode, right-click the bar and select **⏸ Pause Auto-test** or **▶ Resume Auto-test** from the context menu to control scheduling.

### Customizing Averages
* The averages display card defaults to showing metrics computed from the **last 5 successful readings** (ignoring connection errors).
* Click anywhere on the **📊 Session Averages** box (marked by a hand pointer) to open a context menu.
* Select from **Last 5**, **Last 10**, **Last 30**, **Last 60**, or **All readings in session** to customize the calculation window dynamically.

### CSV Exporting
* The application logs speed readings to a local session cache.
* Click the **Export CSV** button to generate a clean, timestamped spreadsheet: `speed_readings_YYYYMMDD_HHMMSS.csv`.
* On Windows systems, the exported CSV file will automatically open in your default spreadsheet viewer (like Microsoft Excel).

---

## 📝 License

This project is licensed under the [MIT License](LICENSE).

