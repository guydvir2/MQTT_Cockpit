import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, timedelta
from file_writer import FileWriter
import os

class GUI:
    def __init__(self, datastore, subscribed_topics=None, auto_save_file=None, mqtt_client=None):
        self.datastore = datastore
        self.subscribed_topics = subscribed_topics or []
        self.auto_save_file = auto_save_file
        self.mqtt_client = mqtt_client
        self.current_month = datetime.now().strftime('%Y-%m')
        self.start_time = datetime.now()
        self.disconnect_count = 0
        self.total_offline_time = 0
        self.last_disconnect_time = None
        self.was_connected = False
        self.connection_log = []  # List of connection events
        self.connection_log_index = 0
        
        if auto_save_file:
            self.load_from_csv(auto_save_file)
        
        # Load existing connection log
        self.load_connection_log()
        
        self.root = tk.Tk()
        self.root.title("MQTT Monitor v0.1")
        self.root.geometry("1200x600")
        
        self.setup_ui()
        self.update_connection_log_display()  # Populate connection log after UI is ready
        self.update_interval = 1000
        self.schedule_update()
    
    def setup_ui(self):
        top_frame = ttk.Frame(self.root, padding="5")
        top_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), padx=5, pady=5)
        
        # Filter frame
        filter_frame = ttk.Frame(top_frame)
        filter_frame.pack(side=tk.TOP, fill=tk.X, expand=True)
        
        ttk.Label(filter_frame, text="From:").grid(row=0, column=0, padx=5)
        self.from_var = tk.StringVar(value="All")
        self.from_combo = ttk.Combobox(filter_frame, textvariable=self.from_var, width=25)
        self.from_combo['values'] = ["All"] + self.subscribed_topics
        self.from_combo.grid(row=0, column=1, padx=5)
        
        ttk.Label(filter_frame, text="Topic:").grid(row=0, column=2, padx=5)
        self.topic_var = tk.StringVar(value="All")
        self.topic_combo = ttk.Combobox(filter_frame, textvariable=self.topic_var, width=30)
        self.topic_combo.grid(row=0, column=3, padx=5)
        
        ttk.Label(filter_frame, text="Date From:").grid(row=0, column=4, padx=5)
        self.start_date = tk.Entry(filter_frame, width=12)
        self.start_date.grid(row=0, column=5, padx=5)
        
        ttk.Label(filter_frame, text="To:").grid(row=0, column=6, padx=5)
        self.end_date = tk.Entry(filter_frame, width=12)
        self.end_date.grid(row=0, column=7, padx=5)
        
        ttk.Button(filter_frame, text="Apply Filter", command=self.apply_filter).grid(row=0, column=8, padx=5)
        ttk.Button(filter_frame, text="Clear", command=self.clear_filter).grid(row=0, column=9, padx=5)
        
        # Send message frame
        send_frame = ttk.LabelFrame(top_frame, text="Send MQTT Message", padding="5")
        send_frame.pack(side=tk.TOP, fill=tk.X, expand=True, pady=(5, 0))
        
        ttk.Label(send_frame, text="Topic:").grid(row=0, column=0, padx=5, sticky=tk.W)
        self.send_topic_var = tk.StringVar()
        self.send_topic_combo = ttk.Combobox(send_frame, textvariable=self.send_topic_var, width=45)
        self.send_topic_combo.grid(row=0, column=1, padx=5, sticky=tk.W)
        
        ttk.Label(send_frame, text="Message:").grid(row=0, column=2, padx=5, sticky=tk.W)
        self.send_message_entry = tk.Entry(send_frame, width=35)
        self.send_message_entry.grid(row=0, column=3, padx=5, sticky=(tk.W, tk.E))
        self.send_message_entry.bind('<Return>', lambda event: self.send_message())
        
        ttk.Button(send_frame, text="Send", command=self.send_message).grid(row=0, column=4, padx=5)
        
        send_frame.columnconfigure(3, weight=1)
        
        # Main content frame with tree and connection log
        content_frame = ttk.Frame(self.root)
        content_frame.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5, pady=5)
        
        # Left side - Message tree
        tree_frame = ttk.Frame(content_frame)
        tree_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        self.tree = ttk.Treeview(tree_frame, columns=('timestamp', 'from_topic', 'topic', 'message'), show='headings')
        self.tree.heading('timestamp', text='Timestamp')
        self.tree.heading('from_topic', text='From')
        self.tree.heading('topic', text='Topic')
        self.tree.heading('message', text='Message')
        
        self.tree.column('timestamp', width=150, minwidth=150, stretch=False)
        self.tree.column('from_topic', width=200, minwidth=200, stretch=False)
        self.tree.column('topic', width=250, minwidth=250, stretch=False)
        self.tree.column('message', width=400)
        
        self.tree.tag_configure('oddrow', background='white')
        self.tree.tag_configure('evenrow', background='#f0f0f0')
        
        tree_scrollbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=tree_scrollbar.set)
        
        self.tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        tree_scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))
        
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)
        
        # Right side - Connection log
        conn_log_frame = ttk.LabelFrame(content_frame, text="MQTT Connection Log", padding="5")
        conn_log_frame.grid(row=0, column=1, sticky=(tk.N, tk.S, tk.E), padx=(5, 0))
        
        self.conn_log_listbox = tk.Listbox(conn_log_frame, width=30, height=25, font=('Courier', 9))
        self.conn_log_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        conn_log_scrollbar = ttk.Scrollbar(conn_log_frame, orient=tk.VERTICAL, command=self.conn_log_listbox.yview)
        self.conn_log_listbox.configure(yscrollcommand=conn_log_scrollbar.set)
        conn_log_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        content_frame.columnconfigure(0, weight=1)
        content_frame.rowconfigure(0, weight=1)
        
        status_frame = ttk.Frame(self.root)
        status_frame.grid(row=2, column=0, sticky=(tk.W, tk.E))

        self.status_var = tk.StringVar(value="Ready")
        self.datetime_var = tk.StringVar(value="")
        self.uptime_var = tk.StringVar(value="Uptime: 00:00:00")
        self.mqtt_status_var = tk.StringVar(value="MQTT: ● | Disconnects: 0 | Offline: 00:00:00")

        ttk.Label(status_frame, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W).pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        # MQTT connection status with fixed width to prevent text crossing
        self.mqtt_status_label = tk.Label(
            status_frame, 
            textvariable=self.mqtt_status_var, 
            relief=tk.SUNKEN, 
            anchor=tk.E, 
            width=50,
            font=('TkDefaultFont', 9)
        )
        self.mqtt_status_label.pack(side=tk.RIGHT)
        
        ttk.Label(status_frame, textvariable=self.datetime_var, relief=tk.SUNKEN, anchor=tk.CENTER, width=20).pack(side=tk.RIGHT)
        ttk.Label(status_frame, textvariable=self.uptime_var, relief=tk.SUNKEN, anchor=tk.CENTER, width=18).pack(side=tk.RIGHT)
        
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)
    
    def schedule_update(self):
        self.update_display()
        
        current_month = datetime.now().strftime('%Y-%m')
        if current_month != self.current_month:
            self.current_month = current_month
        
        if self.auto_save_file and self.datastore.messages:
            filename = self.get_monthly_filename()
            FileWriter.save_to_csv(self.datastore.messages, filename)
        
        self.root.after(self.update_interval, self.schedule_update)
    
    def get_monthly_filename(self):
        logs_dir = "logs"
        if not os.path.exists(logs_dir):
            os.makedirs(logs_dir)
        
        if self.auto_save_file:
            base = os.path.splitext(os.path.basename(self.auto_save_file))[0]
            return os.path.join(logs_dir, f"{base}_{self.current_month}.csv")
        return os.path.join(logs_dir, f"mqtt_data_{self.current_month}.csv")
    
    def load_from_csv(self, base_filename):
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
        self.datetime_var.set(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        
        uptime = datetime.now() - self.start_time
        hours, remainder = divmod(int(uptime.total_seconds()), 3600)
        minutes, seconds = divmod(remainder, 60)
        self.uptime_var.set(f"Uptime: {hours:02d}:{minutes:02d}:{seconds:02d}")
        
        # Track connection status changes and update indicator
        is_connected = self.mqtt_client and self.mqtt_client.connected
        
        if is_connected and not self.was_connected:
            # Just reconnected - add offline time if there was a disconnect
            if self.last_disconnect_time:
                offline_duration = (datetime.now() - self.last_disconnect_time).total_seconds()
                self.total_offline_time += offline_duration
                self.last_disconnect_time = None
            self.was_connected = True
            # Log reconnection
            self.log_connection_event("CONNECTED")
        elif not is_connected and self.was_connected:
            # Just disconnected
            self.disconnect_count += 1
            self.last_disconnect_time = datetime.now()
            self.was_connected = False
            # Log disconnection
            self.log_connection_event("DISCONNECTED")
        elif not is_connected and self.last_disconnect_time:
            # Still disconnected - update current offline time
            current_offline = (datetime.now() - self.last_disconnect_time).total_seconds()
            
        # Calculate total offline time including current disconnect if any
        total_offline = self.total_offline_time
        if self.last_disconnect_time:
            total_offline += (datetime.now() - self.last_disconnect_time).total_seconds()
        
        offline_hours, offline_remainder = divmod(int(total_offline), 3600)
        offline_minutes, offline_seconds = divmod(offline_remainder, 60)
        
        # Update MQTT status with colored indicator
        if is_connected:
            indicator_color = "green"
        else:
            indicator_color = "red"
        
        # Create colored indicator and black text
        self.mqtt_status_var.set(
            f"MQTT: ● | Disconnects: {self.disconnect_count} | "
            f"Offline: {offline_hours:02d}:{offline_minutes:02d}:{offline_seconds:02d}"
        )
        # Only color the indicator part, rest stays black
        self.mqtt_status_label.config(fg='black')
        
        topics = ["All"] + self.datastore.get_all_topics()
        current = self.topic_var.get()
        self.topic_combo['values'] = topics
        if current not in topics:
            self.topic_var.set("All")
        
        # Update send topic dropdown with actual topics from messages
        send_topics = self.datastore.get_all_topics()
        self.send_topic_combo['values'] = send_topics
        
        if (self.from_var.get() == "All" and 
            self.topic_var.get() == "All" and 
            not self.start_date.get() and 
            not self.end_date.get()):
            self.display_messages(self.datastore.messages)
        
        topics_str = ', '.join(self.subscribed_topics) if self.subscribed_topics else 'None'
        self.status_var.set(f"Subscribed: {topics_str} | Total messages: {len(self.datastore.messages)}")
    
    def apply_filter(self):
        from_topic = self.from_var.get()
        from_topics = None if from_topic == "All" else [from_topic]
        
        topic = self.topic_var.get()
        topics = None if topic == "All" else [topic]
        
        start = self.parse_date(self.start_date.get())
        end = self.parse_date(self.end_date.get())
        
        filtered = self.datastore.messages
        if from_topics:
            filtered = [m for m in filtered if m.get('from_topic') in from_topics]
        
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
            from_topic = msg.get('from_topic', 'Unknown')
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
    
    def send_message(self):
        """Send MQTT message from the send controls"""
        if not self.mqtt_client:
            messagebox.showerror("Error", "MQTT client not available")
            return
        
        if not self.mqtt_client.connected:
            messagebox.showwarning("Warning", "MQTT client is not connected")
            return
        
        topic = self.send_topic_var.get().strip()
        message = self.send_message_entry.get().strip()
        
        if not topic:
            messagebox.showwarning("Warning", "Please enter a topic")
            return
        
        if not message:
            messagebox.showwarning("Warning", "Please enter a message")
            return
        
        try:
            self.mqtt_client.publish(topic, message)
            
            # Log the sent message
            self.log_sent_message(topic, message)
            
            # Clear the message entry (no popup confirmation)
            self.send_message_entry.delete(0, tk.END)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to send message: {e}")
    
    def log_sent_message(self, topic, message):
        """Log sent MQTT messages to a file"""
        logs_dir = "logs"
        if not os.path.exists(logs_dir):
            os.makedirs(logs_dir)
        
        log_file = os.path.join(logs_dir, "sent_messages.log")
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        try:
            with open(log_file, 'a', encoding='utf-8') as f:
                f.write(f"[{timestamp}] Topic: {topic} | Message: {message}\n")
        except Exception as e:
            print(f"Error logging sent message: {e}")
    
    def load_connection_log(self):
        """Load connection log from file on startup"""
        logs_dir = "logs"
        log_file = os.path.join(logs_dir, "connection_events.log")
        
        if os.path.exists(log_file):
            try:
                with open(log_file, 'r', encoding='utf-8') as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            # Parse: "1. [2026-02-03 14:30:45] CONNECTED"
                            parts = line.split('. ', 1)
                            if len(parts) == 2:
                                index = int(parts[0])
                                rest = parts[1]
                                # Extract timestamp and event
                                if '] ' in rest:
                                    timestamp_part, event = rest.split('] ', 1)
                                    timestamp = timestamp_part.strip('[')
                                    self.connection_log.append({'index': index, 'timestamp': timestamp, 'event': event})
                                    self.connection_log_index = max(self.connection_log_index, index)
            except Exception as e:
                print(f"Error loading connection log: {e}")
    
    def update_connection_log_display(self):
        """Update the connection log listbox display"""
        self.conn_log_listbox.delete(0, tk.END)
        for entry in self.connection_log:
            log_entry = f"{entry['index']}. {entry['timestamp']} {entry['event']}"
            self.conn_log_listbox.insert(tk.END, log_entry)
        if self.connection_log:
            self.conn_log_listbox.see(tk.END)
    
    def log_connection_event(self, event_type):
        """Log connection/disconnection events"""
        self.connection_log_index += 1
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        log_entry = f"{self.connection_log_index}. {timestamp} {event_type}"
        
        # Add to internal log
        self.connection_log.append({'index': self.connection_log_index, 'timestamp': timestamp, 'event': event_type})
        
        # Update listbox
        self.conn_log_listbox.insert(tk.END, log_entry)
        self.conn_log_listbox.see(tk.END)  # Auto-scroll to bottom
        
        # Save to log file
        self.save_connection_log_to_file(self.connection_log_index, timestamp, event_type)
    
    def save_connection_log_to_file(self, index, timestamp, event_type):
        """Save connection event to log file"""
        logs_dir = "logs"
        if not os.path.exists(logs_dir):
            os.makedirs(logs_dir)
        
        log_file = os.path.join(logs_dir, "connection_events.log")
        
        try:
            with open(log_file, 'a', encoding='utf-8') as f:
                f.write(f"{index}. [{timestamp}] {event_type}\n")
        except Exception as e:
            print(f"Error logging connection event: {e}")
    
    def run(self):
        self.root.mainloop()
