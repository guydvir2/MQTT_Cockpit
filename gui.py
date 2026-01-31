import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, timedelta
from file_writer import FileWriter
import os


class GUI:
    def __init__(self, datastore, subscribed_topics=None, auto_save_file=None):
        self.datastore = datastore
        self.subscribed_topics = subscribed_topics or []
        self.auto_save_file = auto_save_file
        self.current_month = datetime.now().strftime('%Y-%m')
        self.start_time = datetime.now()  # Add this for uptime tracking

        # Load existing data if file exists
        if auto_save_file:
            self.load_from_csv(auto_save_file)

        self.root = tk.Tk()
        self.root.title("MQTT Monitor")
        self.root.geometry("1000x600")

        self.setup_ui()
        self.update_interval = 1000  # ms
        self.schedule_update()

    def setup_ui(self):
        # Top frame for filters
        top_frame = ttk.Frame(self.root, padding="5")
        top_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), padx=5, pady=5)

        # Filter frame
        filter_frame = ttk.Frame(top_frame)
        filter_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Subscription filter (FROM)
        ttk.Label(filter_frame, text="From:").grid(row=0, column=0, padx=5)
        self.from_var = tk.StringVar(value="All")
        self.from_combo = ttk.Combobox(filter_frame, textvariable=self.from_var, width=25)
        self.from_combo['values'] = ["All"] + self.subscribed_topics
        self.from_combo.grid(row=0, column=1, padx=5)

        # Topic filter
        ttk.Label(filter_frame, text="Topic:").grid(row=0, column=2, padx=5)
        self.topic_var = tk.StringVar(value="All")
        self.topic_combo = ttk.Combobox(filter_frame, textvariable=self.topic_var, width=30)
        self.topic_combo.grid(row=0, column=3, padx=5)

        # Date filters
        ttk.Label(filter_frame, text="Date From:").grid(row=0, column=4, padx=5)
        self.start_date = tk.Entry(filter_frame, width=12)
        self.start_date.grid(row=0, column=5, padx=5)

        ttk.Label(filter_frame, text="To:").grid(row=0, column=6, padx=5)
        self.end_date = tk.Entry(filter_frame, width=12)
        self.end_date.grid(row=0, column=7, padx=5)

        # Buttons
        ttk.Button(filter_frame, text="Apply Filter", command=self.apply_filter).grid(row=0, column=8, padx=5)
        ttk.Button(filter_frame, text="Clear", command=self.clear_filter).grid(row=0, column=9, padx=5)

        # Message list (Treeview)
        tree_frame = ttk.Frame(self.root)
        tree_frame.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5, pady=5)

        self.tree = ttk.Treeview(tree_frame, columns=('timestamp', 'from_topic', 'topic', 'message'), show='headings')
        self.tree.heading('timestamp', text='Timestamp')
        self.tree.heading('from_topic', text='From')
        self.tree.heading('topic', text='Topic')
        self.tree.heading('message', text='Message')

        self.tree.column('timestamp', width=150, minwidth=150, stretch=False)
        self.tree.column('from_topic', width=200, minwidth=200, stretch=False)
        self.tree.column('topic', width=250, minwidth=250, stretch=False)
        self.tree.column('message', width=400)

        # Add alternating row colors
        self.tree.tag_configure('oddrow', background='white')
        self.tree.tag_configure('evenrow', background='#f0f0f0')

        scrollbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)

        self.tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))

        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)

        # Status bar with info on right
        status_frame = ttk.Frame(self.root)
        status_frame.grid(row=2, column=0, sticky=(tk.W, tk.E))

        self.status_var = tk.StringVar(value="Ready")
        self.datetime_var = tk.StringVar(value="")
        self.uptime_var = tk.StringVar(value="Uptime: 00:00:00")

        ttk.Label(status_frame, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W).pack(side=tk.LEFT,
                                                                                                  fill=tk.BOTH,
                                                                                                  expand=True)
        ttk.Label(status_frame, textvariable=self.datetime_var, relief=tk.SUNKEN, anchor=tk.CENTER, width=20).pack(
            side=tk.RIGHT)
        ttk.Label(status_frame, textvariable=self.uptime_var, relief=tk.SUNKEN, anchor=tk.CENTER, width=18).pack(
            side=tk.RIGHT)

        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

    def schedule_update(self):
        self.update_display()

        # Check if month changed
        current_month = datetime.now().strftime('%Y-%m')
        if current_month != self.current_month:
            self.current_month = current_month

        # Auto-save with monthly filename
        if self.auto_save_file and self.datastore.messages:
            filename = self.get_monthly_filename()
            FileWriter.save_to_csv(self.datastore.messages, filename)

        self.root.after(self.update_interval, self.schedule_update)

    def get_monthly_filename(self):
        """Generate filename with current month: mqtt_data_YYYY-MM.csv"""
        if self.auto_save_file:
            base = os.path.splitext(self.auto_save_file)[0]
            return f"{base}_{self.current_month}.csv"
        return f"mqtt_data_{self.current_month}.csv"

    def load_from_csv(self, base_filename):
        """Load data from existing CSV file if it exists"""
        filename = self.get_monthly_filename()
        if os.path.exists(filename):
            try:
                import csv
                with open(filename, 'r', encoding='utf-8') as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        parsed = {
                            'timestamp': datetime.fromisoformat(row['Timestamp']),
                            'from_topic': row.get('From', 'Unknown'),
                            'topic': row['Topic'],
                            'message': row['Message'],
                            'raw': f"[{row['Timestamp']}] [{row['Topic']}] {row['Message']}"
                        }
                        self.datastore.add(parsed)
            except Exception as e:
                print(f"Error loading CSV: {e}")

    def update_display(self):
        # Update date/time (single line)
        self.datetime_var.set(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

        # Update uptime
        uptime = datetime.now() - self.start_time
        hours, remainder = divmod(int(uptime.total_seconds()), 3600)
        minutes, seconds = divmod(remainder, 60)
        self.uptime_var.set(f"Uptime: {hours:02d}:{minutes:02d}:{seconds:02d}")

        # Update topic combo
        topics = ["All"] + self.datastore.get_all_topics()
        current = self.topic_var.get()
        self.topic_combo['values'] = topics
        if current not in topics:
            self.topic_var.set("All")

        # Only auto-refresh if no filter active
        if (self.from_var.get() == "All" and
                self.topic_var.get() == "All" and
                not self.start_date.get() and
                not self.end_date.get()):
            self.display_messages(self.datastore.messages)

        # Update status
        topics_str = ', '.join(self.subscribed_topics) if self.subscribed_topics else 'None'
        self.status_var.set(f"Subscribed: {topics_str} | Total messages: {len(self.datastore.messages)}")

    def apply_filter(self):
        from_topic = self.from_var.get()
        from_topics = None if from_topic == "All" else [from_topic]

        topic = self.topic_var.get()
        topics = None if topic == "All" else [topic]

        start = self.parse_date(self.start_date.get())
        end = self.parse_date(self.end_date.get())

        # Filter by subscription first
        filtered = self.datastore.messages
        if from_topics:
            filtered = [m for m in filtered if m.get('from_topic') in from_topics]

        # Then apply other filters
        filtered = self.datastore.filter_list(filtered, topics=topics, start_date=start, end_date=end)
        self.display_messages(filtered)

    def clear_filter(self):
        self.from_var.set("All")
        self.topic_var.set("All")
        self.start_date.delete(0, tk.END)
        self.end_date.delete(0, tk.END)
        self.display_messages(self.datastore.messages)

    def display_messages(self, messages):
        self.tree.delete(*self.tree.get_children())
        for i, msg in enumerate(sorted(messages, key=lambda x: x['timestamp'], reverse=True)):
            tag = 'evenrow' if i % 2 == 0 else 'oddrow'
            from_topic = msg.get('from_topic', 'Unknown')  # Get from parsed data
            self.tree.insert('', 'end', values=(
                msg['timestamp'].strftime('%Y-%m-%d %H:%M:%S'),
                from_topic,
                msg['topic'],
                msg['message']
            ), tags=(tag,))

    def parse_date(self, date_str):
        if not date_str:
            return None
        try:
            return datetime.strptime(date_str, '%Y-%m-%d')
        except:
            return None

    def run(self):
        self.root.mainloop()
