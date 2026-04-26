import subprocess
import statistics
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

class QoSTesterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Тестер QoS (iperf3)")
        self.root.geometry("700x550")
        
        # Параметры
        ttk.Label(root, text="Сервер iperf3:").grid(row=0, column=0, padx=5, pady=5, sticky="e")
        self.server_entry = ttk.Entry(root, width=30)
        self.server_entry.grid(row=0, column=1, padx=5, pady=5)
        self.server_entry.insert(0, "192.168.1.10")  # IP сервера
        
        ttk.Label(root, text="Порт:").grid(row=1, column=0, padx=5, pady=5, sticky="e")
        self.port_entry = ttk.Entry(root, width=10)
        self.port_entry.grid(row=1, column=1, padx=5, pady=5, sticky="w")
        self.port_entry.insert(0, "5201")
        
        # Кнопка запуска
        self.run_button = ttk.Button(root, text="Запустить тест", command=self.run_test)
        self.run_button.grid(row=2, column=0, columnspan=2, pady=10)
        
        # Текстовое поле для лога
        self.log_text = tk.Text(root, height=12, width=80)
        self.log_text.grid(row=3, column=0, columnspan=2, padx=5, pady=5)
        
        # График
        self.figure = Figure(figsize=(6, 3), dpi=100)
        self.ax = self.figure.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.figure, master=root)
        self.canvas.get_tk_widget().grid(row=4, column=0, columnspan=2, padx=5, pady=5)
        
        self.log("Готов к запуску.")
    
    def log(self, message):
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        self.root.update()
    
    def run_iperf_client(self, dscp_value, duration=5):
        """Запускает iperf3 клиент с указанной DSCP меткой"""
        server = self.server_entry.get().strip()
        port = self.port_entry.get().strip()
        
        # Формируем команду: iperf3 -c <server> -p <port> -u -t <duration> --dscp <dscp>
        cmd = ["iperf3", "-c", server, "-p", port, "-u", "-t", str(duration), "--dscp", str(dscp), "-J"]
        self.log(f"Запуск: {' '.join(cmd)}")
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=duration + 10)
            if result.returncode == 0:
                # Парсим JSON вывод iperf3
                import json
                data = json.loads(result.stdout)
                end = data.get("end", {})
                sum_data = end.get("sum", {})
                jitter = sum_data.get("jitter_ms", 0)
                lost = sum_data.get("lost", 0)
                total = sum_data.get("packets", 1)
                loss_percent = (lost / total) * 100 if total > 0 else 0
                throughput = sum_data.get("bits_per_second", 0) / 1e6  # в Мбит/с
                return {
                    "dscp": dscp,
                    "throughput_mbps": round(throughput, 2),
                    "jitter_ms": round(jitter, 2),
                    "loss_percent": round(loss_percent, 2)
                }
            else:
                self.log(f"Ошибка iperf3: {result.stderr}")
                return None
        except subprocess.TimeoutExpired:
            self.log("Таймаут iperf3!")
            return None
        except Exception as e:
            self.log(f"Ошибка: {e}")
            return None
    
    def run_test(self):
        self.run_button.config(state="disabled")
        self.log("="*50)
        self.log("Запуск теста QoS...")
        
        # Запускаем тесты в отдельных потоках, чтобы не блокировать GUI
        def test_thread():
            # Тест 1: Фоновый трафик (DSCP=0, Best Effort)
            self.log("[1/2] Имитация фонового трафика (DSCP=0)...")
            result_be = self.run_iperf_client(0, 5)
            
            # Тест 2: Приоритетный трафик МИС (DSCP=46, Expedited Forwarding)
            self.log("[2/2] Имитация приоритетного трафика (DSCP=46)...")
            result_ef = self.run_iperf_client(46, 5)
            
            # Вывод результатов
            if result_be and result_ef:
                self.log("\n--- Результаты теста QoS ---")
                self.log(f"Фоновый (DSCP 0): Пропускная способность={result_be['throughput_mbps']} Мбит/с, "
                         f"Джиттер={result_be['jitter_ms']} мс, Потери={result_be['loss_percent']}%")
                self.log(f"Приоритетный (DSCP 46): Пропускная способность={result_ef['throughput_mbps']} Мбит/с, "
                         f"Джиттер={result_ef['jitter_ms']} мс, Потери={result_ef['loss_percent']}%")
                
                # Оценка эффективности QoS
                if result_ef['loss_percent'] < result_be['loss_percent']:
                    self.log("✅ QoS работает: приоритетный трафик имеет меньше потерь!")
                else:
                    self.log("❌ QoS неэффективен: потери приоритетного трафика не ниже фонового.")
                
                # Строим график
                self.ax.clear()
                categories = ['Throughput (Мбит/с)', 'Jitter (мс)', 'Loss (%)']
                be_values = [result_be['throughput_mbps'], result_be['jitter_ms'], result_be['loss_percent']]
                ef_values = [result_ef['throughput_mbps'], result_ef['jitter_ms'], result_ef['loss_percent']]
                
                x = range(len(categories))
                width = 0.35
                self.ax.bar([i - width/2 for i in x], be_values, width, label='Фоновый (DSCP 0)', color='red', alpha=0.7)
                self.ax.bar([i + width/2 for i in x], ef_values, width, label='Приоритетный (DSCP 46)', color='green', alpha=0.7)
                self.ax.set_xticks(x)
                self.ax.set_xticklabels(categories)
                self.ax.legend()
                self.ax.set_title("Сравнение фонового и приоритетного трафика")
                self.canvas.draw()
            else:
                self.log("Тест не дал результатов. Проверьте, запущен ли iperf3 сервер.")
            
            self.run_button.config(state="normal")
        
        threading.Thread(target=test_thread, daemon=True).start()

if __name__ == "__main__":
    root = tk.Tk()
    app = QoSTesterApp(root)
    root.mainloop()
