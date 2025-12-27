import psutil
import time
import os
import logging
from datetime import datetime
import tkinter as tk
from tkinter import scrolledtext, ttk, messagebox
import threading

# 自定义日志处理器：将日志输出到GUI文本框
class TextBoxLogger(logging.Handler):
    def __init__(self, text_widget):
        super().__init__()
        self.text_widget = text_widget
        self.text_widget.config(state=tk.DISABLED)  # 初始设为只读

    def emit(self, record):
        # 格式化日志信息
        log_msg = self.format(record) + '\n'
        # 在GUI线程中更新文本框（线程安全）
        self.text_widget.after(0, self._append_log, log_msg)

    def _append_log(self, msg):
        self.text_widget.config(state=tk.NORMAL)
        # 根据日志级别设置颜色
        if 'ERROR' in msg:
            self.text_widget.insert(tk.END, msg, 'error')
        elif 'WARNING' in msg:
            self.text_widget.insert(tk.END, msg, 'warning')
        elif 'INFO' in msg:
            self.text_widget.insert(tk.END, msg, 'info')
        self.text_widget.see(tk.END)  # 自动滚动到末尾
        self.text_widget.config(state=tk.DISABLED)

# 全局变量：控制监测线程的运行状态
is_running = False
monitor_thread = None
idle_seconds = 0

# 配置参数（可在GUI中调整）
CHECK_INTERVAL = 5  # 缩短检测间隔（秒）
IDLE_THRESHOLD = 20  # 空闲阈值（秒）
STEAM_MAIN_PROCESS = "Steam.exe"  # Steam主进程名
CPU_USAGE_THRESHOLD = 1  # CPU占用超过1%判定为活跃
MEMORY_CHANGE_THRESHOLD = 1024 * 1024  # 内存变化超1MB判定为活跃

def get_steam_main_process():
    """获取Steam主进程对象"""
    for proc in psutil.process_iter(['pid', 'name']):
        try:
            if proc.info['name'] and proc.info['name'].lower() == STEAM_MAIN_PROCESS.lower():
                return proc
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return None

def is_steam_downloading():
    """通过Steam主进程的资源占用检测是否下载"""
    steam_proc = get_steam_main_process()
    if not steam_proc:
        logging.warning("未找到Steam主进程")
        return False

    # 获取初始资源状态
    initial_cpu = steam_proc.cpu_percent(interval=1)
    initial_mem = steam_proc.memory_info().rss
    time.sleep(CHECK_INTERVAL)

    # 获取当前资源状态
    current_cpu = steam_proc.cpu_percent(interval=1)
    current_mem = steam_proc.memory_info().rss

    # 判断是否活跃（CPU占用或内存变化达标）
    cpu_active = current_cpu > CPU_USAGE_THRESHOLD
    mem_active = abs(current_mem - initial_mem) > MEMORY_CHANGE_THRESHOLD

    logging.info(f"Steam进程状态 - CPU: {current_cpu}%, 内存变化: {abs(current_mem - initial_mem) / 1024 / 1024:.2f}MB")
    return cpu_active or mem_active

def shutdown_computer():
    """执行关机操作"""
    logging.info("检测到所有游戏下载完成，准备关闭电脑...")
    # 更新GUI状态提示
    root.after(0, lambda: status_label.config(text="准备关闭电脑！", fg="red"))
    if os.name == 'nt':
        os.system('shutdown /s /t 60 /f')
    else:
        os.system('shutdown -h +1')
    # 停止监测
    global is_running
    is_running = False
    root.after(0, lambda: start_btn.config(state=tk.NORMAL))
    root.after(0, lambda: stop_btn.config(state=tk.DISABLED))

def monitor_steam():
    """Steam监测核心逻辑（运行在子线程）"""
    global idle_seconds
    idle_seconds = 0
    while is_running:
        if is_steam_downloading():
            idle_seconds = 0
            logging.info("Steam正在下载游戏...")
            # 更新GUI状态
            root.after(0, lambda: status_label.config(text="Steam正在下载游戏...", fg="green"))
        else:
            idle_seconds += CHECK_INTERVAL
            logging.info(f"Steam暂无下载活动，空闲时长: {idle_seconds}秒")
            # 更新GUI状态
            root.after(0, lambda: status_label.config(
                text=f"Steam暂无下载活动，空闲时长: {idle_seconds}秒",
                fg="orange"
            ))

            if idle_seconds >= IDLE_THRESHOLD:
                shutdown_computer()
                break
        time.sleep(CHECK_INTERVAL)

def start_monitoring():
    """启动监测（按钮点击事件）"""
    global is_running, monitor_thread, CHECK_INTERVAL, IDLE_THRESHOLD
    # 获取GUI中的配置参数
    try:
        CHECK_INTERVAL = int(interval_entry.get())
        IDLE_THRESHOLD = int(threshold_entry.get())
        if CHECK_INTERVAL < 1 or IDLE_THRESHOLD < 5:
            messagebox.showerror("参数错误", "检测间隔需≥1秒，空闲阈值需≥5秒！")
            return
    except ValueError:
        messagebox.showerror("参数错误", "请输入有效的数字！")
        return

    if not is_running:
        is_running = True
        start_btn.config(state=tk.DISABLED)
        stop_btn.config(state=tk.NORMAL)
        status_label.config(text="监测已启动...", fg="blue")
        # 清空日志框
        log_text.config(state=tk.NORMAL)
        log_text.delete(1.0, tk.END)
        log_text.config(state=tk.DISABLED)
        # 启动子线程执行监测（避免阻塞GUI）
        monitor_thread = threading.Thread(target=monitor_steam, daemon=True)
        monitor_thread.start()

def stop_monitoring():
    """停止监测（按钮点击事件）"""
    global is_running
    if is_running:
        is_running = False
        start_btn.config(state=tk.NORMAL)
        stop_btn.config(state=tk.DISABLED)
        status_label.config(text="监测已停止", fg="gray")
        logging.info("用户手动停止监测")

def on_closing():
    """窗口关闭事件"""
    global is_running
    if is_running:
        if messagebox.askyesno("确认退出", "监测正在运行，确定要退出吗？"):
            is_running = False
            root.destroy()
    else:
        root.destroy()

# 创建主窗口
root = tk.Tk()
root.title("Steam下载完成后关机工具")
root.geometry("850x600")  # 加宽窗口，适配注释显示
root.resizable(True, True)

# 1. 配置参数区域
config_frame = ttk.LabelFrame(root, text="配置参数（鼠标悬停可查看说明）")
config_frame.pack(padx=10, pady=5, fill=tk.X)

# 检测间隔
interval_label = ttk.Label(config_frame, text="检测间隔（秒）：")
interval_label.grid(row=0, column=0, padx=5, pady=5, sticky=tk.W)
interval_label.tooltip = "每隔X秒检查一次Steam的下载状态"  # 悬停提示
interval_entry = ttk.Entry(config_frame, width=10)
interval_entry.grid(row=0, column=1, padx=5, pady=5)
interval_entry.insert(0, str(CHECK_INTERVAL))

# 空闲阈值（增加注释和悬停提示）
threshold_label = ttk.Label(config_frame, text="空闲阈值（秒）：")
threshold_label.grid(row=0, column=2, padx=5, pady=5, sticky=tk.W)
# 给空闲阈值添加悬停提示
threshold_label.tooltip = "Steam连续无下载活动的时长达到该值时，判定下载完成并触发关机\n（建议≥10秒，避免下载短暂停顿导致误关机）"
threshold_entry = ttk.Entry(config_frame, width=10)
threshold_entry.grid(row=0, column=3, padx=5, pady=5)
threshold_entry.insert(0, str(IDLE_THRESHOLD))

# 空闲阈值注释（新增：直观的文字说明）
tips_label = tk.Label(config_frame, text="💡 空闲阈值说明：Steam连续无下载活动达到该时长则触发关机",
                      fg="#666666", font=("Arial", 9))
tips_label.grid(row=1, column=0, columnspan=4, padx=5, pady=2, sticky=tk.W)

# 2. 控制按钮区域
btn_frame = ttk.Frame(root)
btn_frame.pack(padx=10, pady=5, fill=tk.X)

start_btn = ttk.Button(btn_frame, text="启动监测", command=start_monitoring)
start_btn.pack(side=tk.LEFT, padx=5)

stop_btn = ttk.Button(btn_frame, text="停止监测", command=stop_monitoring, state=tk.DISABLED)
stop_btn.pack(side=tk.LEFT, padx=5)

# 3. 状态提示区域（改为原生tk.Label，支持fg参数）
status_label = tk.Label(root, text="未启动监测", fg="gray", font=("Arial", 10, "bold"))
status_label.pack(padx=10, pady=5, anchor=tk.W)

# 4. 日志显示区域
log_frame = ttk.LabelFrame(root, text="运行日志")
log_frame.pack(padx=10, pady=5, fill=tk.BOTH, expand=True)

log_text = scrolledtext.ScrolledText(log_frame, wrap=tk.WORD, font=("Consolas", 9))
log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
# 设置日志颜色标签
log_text.tag_config('info', foreground='black')
log_text.tag_config('warning', foreground='orange')
log_text.tag_config('error', foreground='red')

# ===== 新增：添加鼠标悬停提示功能 =====
def show_tooltip(event):
    """显示悬停提示"""
    widget = event.widget
    if hasattr(widget, 'tooltip'):
        # 创建提示窗口
        tooltip_win = tk.Toplevel(widget)
        tooltip_win.wm_overrideredirect(True)  # 去掉窗口边框
        tooltip_win.wm_geometry(f"+{event.x_root+10}+{event.y_root+10}")  # 定位在鼠标右侧
        # 显示提示文本（支持换行）
        tip_label = tk.Label(tooltip_win, text=widget.tooltip, bg="#FFFFE0",
                             padx=5, pady=2, font=("Arial", 9), wraplength=300)
        tip_label.pack()
        # 保存提示窗口引用，用于关闭
        widget.tooltip_win = tooltip_win

def hide_tooltip(event):
    """隐藏悬停提示"""
    widget = event.widget
    if hasattr(widget, 'tooltip_win'):
        widget.tooltip_win.destroy()
        del widget.tooltip_win

# 为参数标签绑定悬停提示
for label in [interval_label, threshold_label]:
    label.bind('<Enter>', show_tooltip)
    label.bind('<Leave>', hide_tooltip)

# 配置日志系统（仅输出到GUI文本框）
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
# 移除默认的控制台处理器
root_logger = logging.getLogger()
for handler in root_logger.handlers[:]:
    root_logger.removeHandler(handler)
# 添加自定义的文本框处理器
text_handler = TextBoxLogger(log_text)
formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
text_handler.setFormatter(formatter)
root_logger.addHandler(text_handler)

# 窗口关闭事件绑定
root.protocol("WM_DELETE_WINDOW", on_closing)

# 检查psutil是否安装
try:
    import psutil
except ImportError:
    messagebox.showerror("依赖缺失", "缺少psutil库，请先执行：pip install psutil")
    root.destroy()

if __name__ == "__main__":
    root.mainloop()