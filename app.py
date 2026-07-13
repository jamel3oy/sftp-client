import os
import stat
import sys
import threading
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

# Attempt to import paramiko. If missing, show a descriptive error to help the user.
try:
    import paramiko
except ImportError:
    print("Error: 'paramiko' library is required to run this SFTP application.")
    print("Please install it using: pip install paramiko")
    sys.exit(1)


class SFTPApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Secure SFTP File Manager")
        self.geometry("1100x700")
        self.minimum_size = (900, 600)
        self.minsize(*self.minimum_size)

        # SFTP Connection State
        self.ssh_client = None
        self.sftp_client = None
        self.current_remote_dir = "/"
        self.current_local_dir = os.path.expanduser("~")

        # Configure styling
        self.style = ttk.Style()
        self.style.theme_use("clam")
        self.configure_styles()

        # Build UI layout
        self.create_widgets()
        
        # Populate initial local directory
        self.update_local_list()

    def configure_styles(self):
        """Sets up a clean, modern color scheme and layout styling."""
        # Color palette
        self.bg_dark = "#1e1e24"
        self.bg_light = "#f5f6fa"
        self.accent_color = "#2f3640"
        self.text_color = "#2f3640"

        self.style.configure(".", background=self.bg_light, foreground=self.text_color)
        self.style.configure("TFrame", background=self.bg_light)
        
        # Top connection bar style
        self.style.configure("Header.TFrame", background=self.bg_dark)
        self.style.configure("Header.TLabel", background=self.bg_dark, foreground="#ffffff", font=("Helvetica", 10, "bold"))
        self.style.configure("Header.TButton", background="#353b48", foreground="#ffffff", borderwidth=0, font=("Helvetica", 9, "bold"))
        self.style.map("Header.TButton", background=[("active", "#718093")])

        # Button styling
        self.style.configure("Action.TButton", font=("Helvetica", 9, "bold"))
        self.style.configure("Transfer.TButton", font=("Helvetica", 11, "bold"), padding=5)

    def create_widgets(self):
        """Creates and packs all main interface widgets."""
        # Main layout structure:
        # 1. Connection Header (Top)
        # 2. Main Content Split Panel (Middle)
        #    - Left: Local Explorer
        #    - Center: Action Buttons (Upload / Download)
        #    - Right: Remote Explorer
        # 3. Status Bar (Bottom)

        # --- 1. Connection Header ---
        header = ttk.Frame(self, style="Header.TFrame", padding=10)
        header.pack(fill=tk.X, side=tk.TOP)

        # Host
        ttk.Label(header, text="Host:", style="Header.TLabel").grid(row=0, column=0, padx=5, pady=5, sticky=tk.W)
        self.host_entry = ttk.Entry(header, width=20)
        self.host_entry.insert(0, "127.0.0.1")
        self.host_entry.grid(row=0, column=1, padx=5, pady=5)

        # Port
        ttk.Label(header, text="Port:", style="Header.TLabel").grid(row=0, column=2, padx=5, pady=5, sticky=tk.W)
        self.port_entry = ttk.Entry(header, width=6)
        self.port_entry.insert(0, "22")
        self.port_entry.grid(row=0, column=3, padx=5, pady=5)

        # Username
        ttk.Label(header, text="Username:", style="Header.TLabel").grid(row=0, column=4, padx=5, pady=5, sticky=tk.W)
        self.user_entry = ttk.Entry(header, width=15)
        self.user_entry.grid(row=0, column=5, padx=5, pady=5)

        # Password
        ttk.Label(header, text="Password:", style="Header.TLabel").grid(row=0, column=6, padx=5, pady=5, sticky=tk.W)
        self.pass_entry = ttk.Entry(header, width=15, show="*")
        self.pass_entry.grid(row=0, column=7, padx=5, pady=5)

        # Private Key Path (Optional)
        ttk.Label(header, text="Private Key:", style="Header.TLabel").grid(row=1, column=0, padx=5, pady=5, sticky=tk.W)
        self.key_entry = ttk.Entry(header, width=20)
        self.key_entry.grid(row=1, column=1, columnspan=4, padx=5, pady=5, sticky=tk.EW)
        
        self.browse_key_btn = ttk.Button(header, text="Browse Key", style="Header.TButton", command=self.browse_private_key)
        self.browse_key_btn.grid(row=1, column=5, padx=5, pady=5, sticky=tk.W)

        # Connect / Disconnect Buttons
        self.conn_btn = ttk.Button(header, text="Connect", style="Header.TButton", command=self.toggle_connection)
        self.conn_btn.grid(row=0, column=8, rowspan=2, padx=15, pady=5, sticky=tk.NSEW)

        # --- 2. Main Content Frame ---
        content = ttk.Frame(self, padding=10)
        content.pack(fill=tk.BOTH, expand=True)

        # Configure columns for resizing
        content.columnconfigure(0, weight=4) # Local Explorer
        content.columnconfigure(1, weight=1) # Action Buttons column
        content.columnconfigure(2, weight=4) # Remote Explorer
        content.rowconfigure(0, weight=1)

        # -- Left Panel: Local Files --
        local_frame = ttk.Frame(content)
        local_frame.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 5))

        ttk.Label(local_frame, text="💻 Local Filesystem", font=("Helvetica", 11, "bold")).pack(anchor=tk.W, pady=(0, 5))
        
        # Path navigation bar
        local_path_frame = ttk.Frame(local_frame)
        local_path_frame.pack(fill=tk.X, pady=2)
        self.local_path_entry = ttk.Entry(local_path_frame)
        self.local_path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.local_path_entry.bind("<Return>", lambda e: self.change_local_dir(self.local_path_entry.get()))
        
        local_up_btn = ttk.Button(local_path_frame, text="Parent ⬆️", width=8, command=self.local_dir_up)
        local_up_btn.pack(side=tk.RIGHT, padx=(5, 0))

        # Local File Treeview
        self.local_tree = ttk.Treeview(local_frame, columns=("size", "mtime"), selectmode="browse")
        self.local_tree.heading("#0", text="Name", anchor=tk.W)
        self.local_tree.heading("size", text="Size", anchor=tk.W)
        self.local_tree.heading("mtime", text="Modified", anchor=tk.W)
        self.local_tree.column("#0", width=250, minwidth=150, stretch=True)
        self.local_tree.column("size", width=80, minwidth=50, stretch=False)
        self.local_tree.column("mtime", width=130, minwidth=100, stretch=False)
        self.local_tree.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)

        local_scroll = ttk.Scrollbar(local_frame, orient="vertical", command=self.local_tree.yview)
        local_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.local_tree.configure(yscrollcommand=local_scroll.set)

        self.local_tree.bind("<Double-1>", self.on_local_double_click)

        # Context Menu / Operation Buttons for Local Frame
        local_ctrl_frame = ttk.Frame(local_frame, padding=(0, 5))
        local_ctrl_frame.pack(fill=tk.X)
        ttk.Button(local_ctrl_frame, text="🔄 Refresh", style="Action.TButton", command=self.update_local_list).pack(side=tk.LEFT, padx=2)
        ttk.Button(local_ctrl_frame, text="📁➕ New Dir", style="Action.TButton", command=self.create_local_directory).pack(side=tk.LEFT, padx=2)
        ttk.Button(local_ctrl_frame, text="❌ Delete", style="Action.TButton", command=self.delete_local_file).pack(side=tk.LEFT, padx=2)

        # -- Middle Panel: Control Buttons --
        btn_frame = ttk.Frame(content)
        btn_frame.grid(row=0, column=1, sticky=tk.NS, padx=5)

        # Push items to vertical center
        spacer_top = ttk.Label(btn_frame, text="")
        spacer_top.pack(fill=tk.BOTH, expand=True)

        self.upload_btn = ttk.Button(btn_frame, text="Upload ➡️\n(To SFTP)", style="Transfer.TButton", state=tk.DISABLED, command=self.upload_selected)
        self.upload_btn.pack(fill=tk.X, pady=10)

        self.download_btn = ttk.Button(btn_frame, text="⬅️ Download\n(To Local)", style="Transfer.TButton", state=tk.DISABLED, command=self.download_selected)
        self.download_btn.pack(fill=tk.X, pady=10)

        spacer_bottom = ttk.Label(btn_frame, text="")
        spacer_bottom.pack(fill=tk.BOTH, expand=True)

        # -- Right Panel: SFTP Remote Files --
        remote_frame = ttk.Frame(content)
        remote_frame.grid(row=0, column=2, sticky=tk.NSEW, padx=(5, 0))

        ttk.Label(remote_frame, text="🌐 Remote Filesystem (SFTP Server)", font=("Helvetica", 11, "bold")).pack(anchor=tk.W, pady=(0, 5))

        # Remote navigation bar
        remote_path_frame = ttk.Frame(remote_frame)
        remote_path_frame.pack(fill=tk.X, pady=2)
        self.remote_path_entry = ttk.Entry(remote_path_frame)
        self.remote_path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.remote_path_entry.bind("<Return>", lambda e: self.change_remote_dir(self.remote_path_entry.get()))
        
        remote_up_btn = ttk.Button(remote_path_frame, text="Parent ⬆️", width=8, command=self.remote_dir_up)
        remote_up_btn.pack(side=tk.RIGHT, padx=(5, 0))

        # Remote Treeview
        self.remote_tree = ttk.Treeview(remote_frame, columns=("size", "mtime"), selectmode="browse")
        self.remote_tree.heading("#0", text="Name", anchor=tk.W)
        self.remote_tree.heading("size", text="Size", anchor=tk.W)
        self.remote_tree.heading("mtime", text="Modified", anchor=tk.W)
        self.remote_tree.column("#0", width=250, minwidth=150, stretch=True)
        self.remote_tree.column("size", width=80, minwidth=50, stretch=False)
        self.remote_tree.column("mtime", width=130, minwidth=100, stretch=False)
        self.remote_tree.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)

        remote_scroll = ttk.Scrollbar(remote_frame, orient="vertical", command=self.remote_tree.yview)
        remote_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.remote_tree.configure(yscrollcommand=remote_scroll.set)

        self.remote_tree.bind("<Double-1>", self.on_remote_double_click)

        # Context Menu / Operation Buttons for Remote Frame
        remote_ctrl_frame = ttk.Frame(remote_frame, padding=(0, 5))
        remote_ctrl_frame.pack(fill=tk.X)
        ttk.Button(remote_ctrl_frame, text="🔄 Refresh", style="Action.TButton", command=self.update_remote_list).pack(side=tk.LEFT, padx=2)
        ttk.Button(remote_ctrl_frame, text="📁➕ New Dir", style="Action.TButton", command=self.create_remote_directory).pack(side=tk.LEFT, padx=2)
        ttk.Button(remote_ctrl_frame, text="❌ Delete", style="Action.TButton", command=self.delete_remote_file).pack(side=tk.LEFT, padx=2)

        # --- 3. Status Bar ---
        self.status_frame = ttk.Frame(self, padding=(10, 5))
        self.status_frame.pack(fill=tk.X, side=tk.BOTTOM)
        
        self.status_label = ttk.Label(self.status_frame, text="Ready.", font=("Helvetica", 9))
        self.status_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.progress_bar = ttk.Progressbar(self.status_frame, mode="determinate", length=200)
        # Keep progress bar hidden until a transfer starts
        self.progress_bar.pack(side=tk.RIGHT, padx=5)
        self.progress_bar.pack_forget()

    # --- Utility UI Functions ---
    
    def log(self, text, is_error=False):
        """Helper to write logging events into the status bar."""
        icon = "⚠️" if is_error else "ℹ️"
        self.status_label.config(text=f"{icon} {text}")
        if is_error:
            print(f"ERROR: {text}", file=sys.stderr)
        else:
            print(f"INFO: {text}")

    def browse_private_key(self):
        """Prompts user to select an SSH private key file."""
        filepath = filedialog.askopenfilename(
            title="Select SSH Private Key",
            filetypes=[("All Files", "*"), ("Key Files", "*.pem;*.key;*.id_rsa")]
        )
        if filepath:
            self.key_entry.delete(0, tk.END)
            self.key_entry.insert(0, filepath)

    # --- Connection Management ---

    def toggle_connection(self):
        """Switches between connection state and disconnection state."""
        if self.sftp_client is None:
            # Gather UI Inputs
            host = self.host_entry.get().strip()
            port_str = self.port_entry.get().strip()
            username = self.user_entry.get().strip()
            password = self.pass_entry.get()
            pkey_path = self.key_entry.get().strip()

            if not host or not username:
                messagebox.showerror("Validation Error", "Host and Username are mandatory fields.")
                return

            try:
                port = int(port_str)
            except ValueError:
                messagebox.showerror("Validation Error", "Port must be a valid integer.")
                return

            self.log("Attempting connection to server...")
            self.conn_btn.config(state=tk.DISABLED, text="Connecting...")
            
            # Start connecting process in a separate background thread
            threading.Thread(
                target=self.bg_connect, 
                args=(host, port, username, password, pkey_path), 
                daemon=True
            ).start()
        else:
            self.disconnect()

    def bg_connect(self, host, port, username, password, pkey_path):
        """Background thread execution handler for starting SSH / SFTP connection."""
        try:
            self.ssh_client = paramiko.SSHClient()
            self.ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

            # Attempt Authentication using SSH Key or Password
            pkey = None
            if pkey_path:
                try:
                    # Try RSA key decrypting
                    pkey = paramiko.RSAKey.from_private_key_file(pkey_path, password=password if password else None)
                except paramiko.ssh_exception.SSHException:
                    try:
                        # Try Ed25519 fallback
                        pkey = paramiko.Ed25519Key.from_private_key_file(pkey_path, password=password if password else None)
                    except Exception as e:
                        raise ValueError(f"Failed to read private key. Ensure path and password are correct. Details: {e}")

            # Connect Core Client
            self.ssh_client.connect(
                hostname=host,
                port=port,
                username=username,
                password=password if not pkey else None,
                pkey=pkey,
                timeout=10,
                allow_agent=True,
                look_for_keys=True
            )

            self.sftp_client = self.ssh_client.open_sftp()
            self.current_remote_dir = self.sftp_client.getcwd()
            if not self.current_remote_dir:
                self.current_remote_dir = "/"

            # Transition UI updates safely to main thread
            self.after(0, self.on_connect_success)

        except Exception as e:
            self.after(0, lambda err=e: self.on_connect_fail(err))

    def on_connect_success(self):
        """Executed on main UI thread upon a successful background connection."""
        self.conn_btn.config(state=tk.NORMAL, text="Disconnect")
        self.upload_btn.config(state=tk.NORMAL)
        self.download_btn.config(state=tk.NORMAL)
        self.log("Connected successfully.")
        
        # Lock credentials form fields
        self.host_entry.config(state=tk.DISABLED)
        self.port_entry.config(state=tk.DISABLED)
        self.user_entry.config(state=tk.DISABLED)
        self.pass_entry.config(state=tk.DISABLED)
        self.key_entry.config(state=tk.DISABLED)
        self.browse_key_btn.config(state=tk.DISABLED)

        # Retrieve remote file structure
        self.update_remote_list()

    def on_connect_fail(self, error):
        """Executed on main UI thread if the background connection failed."""
        self.conn_btn.config(state=tk.NORMAL, text="Connect")
        self.log(f"Connection failed: {error}", is_error=True)
        messagebox.showerror("Connection Error", f"Failed to connect to SFTP Host:\n{error}")
        self.disconnect()

    def disconnect(self):
        """Disconnects SFTP and SSH clients safely and resets credential forms."""
        self.log("Disconnecting...")
        if self.sftp_client:
            try:
                self.sftp_client.close()
            except Exception:
                pass
            self.sftp_client = None

        if self.ssh_client:
            try:
                self.ssh_client.close()
            except Exception:
                pass
            self.ssh_client = None

        # Reset UI
        self.conn_btn.config(state=tk.NORMAL, text="Connect")
        self.upload_btn.config(state=tk.DISABLED)
        self.download_btn.config(state=tk.DISABLED)
        self.remote_tree.delete(*self.remote_tree.get_children())
        self.remote_path_entry.delete(0, tk.END)

        self.host_entry.config(state=tk.NORMAL)
        self.port_entry.config(state=tk.NORMAL)
        self.user_entry.config(state=tk.NORMAL)
        self.pass_entry.config(state=tk.NORMAL)
        self.key_entry.config(state=tk.NORMAL)
        self.browse_key_btn.config(state=tk.NORMAL)
        
        self.log("Disconnected.")

    # --- Local File System Navigator Operations ---

    def update_local_list(self):
        """Refreshes the treeview directory contents of the active Local path."""
        self.local_tree.delete(*self.local_tree.get_children())
        self.local_path_entry.delete(0, tk.END)
        self.local_path_entry.insert(0, self.current_local_dir)

        try:
            entries = os.scandir(self.current_local_dir)
            # Sort with directories first, then alphabetically
            sorted_entries = sorted(entries, key=lambda e: (not e.is_dir(), e.name.lower()))
            
            for entry in sorted_entries:
                try:
                    stat_info = entry.stat()
                    size_str = self.format_size(stat_info.st_size) if not entry.is_dir() else "<DIR>"
                    mtime_str = datetime.fromtimestamp(stat_info.st_mtime).strftime("%Y-%m-%d %H:%M")
                    icon = "📁 " if entry.is_dir() else "📄 "
                    
                    self.local_tree.insert(
                        "", 
                        tk.END, 
                        text=f"{icon}{entry.name}", 
                        values=(size_str, mtime_str),
                        tags=("dir" if entry.is_dir() else "file")
                    )
                except OSError:
                    # Skip files/folders with broken permissions/temporary blocks
                    continue
        except Exception as e:
            self.log(f"Error accessing local directory: {e}", is_error=True)

    def change_local_dir(self, target_path):
        """Navigates to specified local filesystem path if valid."""
        if os.path.isdir(target_path):
            self.current_local_dir = os.path.abspath(target_path)
            self.update_local_list()
        else:
            messagebox.showerror("Error", f"Path is not a valid directory:\n{target_path}")
            self.update_local_list()

    def local_dir_up(self):
        """Navigates local scope one level up."""
        parent_dir = os.path.dirname(self.current_local_dir)
        if parent_dir != self.current_local_dir:
            self.current_local_dir = parent_dir
            self.update_local_list()

    def on_local_double_click(self, event):
        """Action handler on double-clicking directory nodes in local Treeview."""
        item_id = self.local_tree.identify_row(event.y)
        if not item_id:
            return
        
        item_text = self.local_tree.item(item_id, "text")
        # Extract name by stripping prefix directory icons
        clean_name = item_text[2:] if item_text.startswith("📁 ") or item_text.startswith("📄 ") else item_text
        target_path = os.path.join(self.current_local_dir, clean_name)

        if os.path.isdir(target_path):
            self.change_local_dir(target_path)

    def create_local_directory(self):
        """Prompts user to safely add a new folder to active Local path."""
        dirname = self.simple_prompt_modal("Create Local Folder", "Enter folder name:")
        if dirname:
            target = os.path.join(self.current_local_dir, dirname)
            try:
                os.makedirs(target, exist_ok=True)
                self.update_local_list()
                self.log(f"Created local directory: {dirname}")
            except Exception as e:
                messagebox.showerror("Error", f"Could not create directory:\n{e}")

    def delete_local_file(self):
        """Deletes selected file or folder in local Explorer (Prompts confirmation)."""
        selected_item = self.local_tree.selection()
        if not selected_item:
            messagebox.showwarning("No Selection", "Please choose a local file or folder to delete.")
            return

        item_text = self.local_tree.item(selected_item[0], "text")
        clean_name = item_text[2:] if item_text.startswith("📁 ") or item_text.startswith("📄 ") else item_text
        target_path = os.path.join(self.current_local_dir, clean_name)

        confirm = messagebox.askyesno("Confirm Delete", f"Are you sure you want to delete?\n{clean_name}")
        if confirm:
            try:
                if os.path.isdir(target_path):
                    os.rmdir(target_path) # Deletes empty dirs; avoids deep recursive accidents by default
                else:
                    os.remove(target_path)
                self.update_local_list()
                self.log(f"Deleted {clean_name} locally.")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to delete local object:\n{e}")

    # --- SFTP Remote File System Navigator Operations ---

    def update_remote_list(self):
        """Retrieves and populates items in the active remote SFTP workspace directory."""
        if not self.sftp_client:
            return

        self.remote_tree.delete(*self.remote_tree.get_children())
        self.remote_path_entry.delete(0, tk.END)
        self.remote_path_entry.insert(0, self.current_remote_dir)

        # Perform server network read safely in background
        self.log("Fetching remote file list...")
        threading.Thread(target=self.bg_fetch_remote, daemon=True).start()

    def bg_fetch_remote(self):
        """Thread worker loading directory and stat structures from remote client."""
        try:
            raw_entries = self.sftp_client.listdir_attr(self.current_remote_dir)
            
            # Helper to categorize entries
            folders = []
            files = []
            
            for attr in raw_entries:
                name = attr.filename
                if name in (".", ".."):
                    continue
                
                is_dir = stat.S_ISDIR(attr.st_mode)
                mtime_str = datetime.fromtimestamp(attr.st_mtime).strftime("%Y-%m-%d %H:%M") if attr.st_mtime else "-"
                
                entry_data = {
                    "name": name,
                    "size_str": self.format_size(attr.st_size) if not is_dir else "<DIR>",
                    "mtime_str": mtime_str,
                    "is_dir": is_dir
                }
                
                if is_dir:
                    folders.append(entry_data)
                else:
                    files.append(entry_data)
            
            # Order alpha-directories first, then files
            folders.sort(key=lambda x: x["name"].lower())
            files.sort(key=lambda x: x["name"].lower())
            all_sorted = folders + files

            # Inject list into GUI from thread
            self.after(0, lambda: self.on_fetch_remote_success(all_sorted))

        except Exception as e:
            self.after(0, lambda err=e: self.on_fetch_remote_fail(err))

    def on_fetch_remote_success(self, entry_list):
        """Safely paints retrieved remote structure on the main thread UI."""
        for item in entry_list:
            icon = "📁 " if item["is_dir"] else "📄 "
            self.remote_tree.insert(
                "", 
                tk.END, 
                text=f"{icon}{item['name']}", 
                values=(item["size_str"], item["mtime_str"])
            )
        self.log("Remote list refreshed successfully.")

    def on_fetch_remote_fail(self, error):
        """Alerts directory reading failures."""
        self.log(f"Failed to read remote directory: {error}", is_error=True)
        messagebox.showerror("SFTP Read Error", f"Unable to read folder path:\n{error}")

    def change_remote_dir(self, target_path):
        """Transitions remote cursor context directory."""
        if not self.sftp_client:
            return
        
        self.log(f"Changing remote directory to {target_path}...")
        threading.Thread(target=self.bg_change_remote_dir, args=(target_path,), daemon=True).start()

    def bg_change_remote_dir(self, target_path):
        """Verifies remote directory validity before changing state paths."""
        try:
            # Clean root resolution for relative traversals
            original_dir = self.sftp_client.getcwd()
            try:
                self.sftp_client.chdir(target_path)
                resolved_path = self.sftp_client.getcwd()
                self.current_remote_dir = resolved_path if resolved_path else target_path
            finally:
                # Always restore default client working context index internally
                if original_dir:
                    self.sftp_client.chdir(original_dir)
            
            self.after(0, self.update_remote_list)
        except Exception as e:
            self.after(0, lambda err=e: self.on_change_remote_dir_fail(err))

    def on_change_remote_dir_fail(self, error):
        self.log(f"Remote folder transition failed: {error}", is_error=True)
        messagebox.showerror("Error", f"Could not navigate path on remote:\n{error}")
        self.update_remote_list()

    def remote_dir_up(self):
        """Sets target path to parent folder context."""
        if self.current_remote_dir == "/":
            return
        
        # Calculate parent path manually
        parts = self.current_remote_dir.rstrip("/").split("/")
        if len(parts) <= 1:
            parent = "/"
        else:
            parent = "/".join(parts[:-1])
            if not parent:
                parent = "/"
        
        self.change_remote_dir(parent)

    def on_remote_double_click(self, event):
        """SFTP Folder dive double click hook on GUI Treeview."""
        item_id = self.remote_tree.identify_row(event.y)
        if not item_id:
            return
        
        item_text = self.remote_tree.item(item_id, "text")
        clean_name = item_text[2:] if item_text.startswith("📁 ") or item_text.startswith("📄 ") else item_text
        
        # Avoid navigation if node tag/text isn't folder
        if item_text.startswith("📁 "):
            separator = "" if self.current_remote_dir.endswith("/") else "/"
            target_path = f"{self.current_remote_dir}{separator}{clean_name}"
            self.change_remote_dir(target_path)

    def create_remote_directory(self):
        """Sends new remote directory creation request command."""
        if not self.sftp_client:
            return
        dirname = self.simple_prompt_modal("Create Remote Folder", "Enter folder name:")
        if dirname:
            separator = "" if self.current_remote_dir.endswith("/") else "/"
            target = f"{self.current_remote_dir}{separator}{dirname}"
            try:
                self.sftp_client.mkdir(target)
                self.update_remote_list()
                self.log(f"Created remote directory: {dirname}")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to create directory on SFTP server:\n{e}")

    def delete_remote_file(self):
        """Removes remote file or folder."""
        if not self.sftp_client:
            return
        selected_item = self.remote_tree.selection()
        if not selected_item:
            messagebox.showwarning("No Selection", "Please choose a remote file or folder to delete.")
            return

        item_text = self.remote_tree.item(selected_item[0], "text")
        clean_name = item_text[2:] if item_text.startswith("📁 ") or item_text.startswith("📄 ") else item_text
        
        separator = "" if self.current_remote_dir.endswith("/") else "/"
        target_path = f"{self.current_remote_dir}{separator}{clean_name}"

        confirm = messagebox.askyesno("Confirm Delete", f"Are you sure you want to delete from server?\n{clean_name}")
        if confirm:
            try:
                if item_text.startswith("📁 "):
                    self.sftp_client.rmdir(target_path)
                else:
                    self.sftp_client.remove(target_path)
                self.update_remote_list()
                self.log(f"Deleted {clean_name} from server.")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to delete remote item:\n{e}")

    # --- File Transfer Infrastructure (Upload / Download) ---

    def upload_selected(self):
        """Initiates file upload from Local Treeview to current SFTP workspace path."""
        selected_item = self.local_tree.selection()
        if not selected_item:
            messagebox.showwarning("No Selection", "Please select a local file to upload.")
            return

        item_text = self.local_tree.item(selected_item[0], "text")
        # Check if selection is folder
        if item_text.startswith("📁 "):
            messagebox.showinfo("Not Supported", "Directory transfers are not supported. Please select individual files.")
            return
            
        clean_name = item_text[2:] if item_text.startswith("📄 ") else item_text
        local_filepath = os.path.join(self.current_local_dir, clean_name)
        
        separator = "" if self.current_remote_dir.endswith("/") else "/"
        remote_filepath = f"{self.current_remote_dir}{separator}{clean_name}"

        self.start_transfer_ui("Uploading file...")
        
        threading.Thread(
            target=self.bg_upload, 
            args=(local_filepath, remote_filepath), 
            daemon=True
        ).start()

    def bg_upload(self, local_path, remote_path):
        """Worker thread for streaming local bytes to the remote SFTP Server."""
        try:
            total_size = os.path.getsize(local_path)
            
            # Progress callback handler
            def callback(transferred, total):
                progress = int((transferred / total_size) * 100) if total_size > 0 else 100
                self.after(0, lambda p=progress: self.update_transfer_progress(p))

            self.sftp_client.put(local_path, remote_path, callback=callback)
            self.after(0, self.on_transfer_complete, "Upload successful", True)
        except Exception as e:
            self.after(0, self.on_transfer_complete, f"Upload failed: {e}", False)

    def download_selected(self):
        """Initiates file download from Remote SFTP Treeview to current local directory."""
        selected_item = self.remote_tree.selection()
        if not selected_item:
            messagebox.showwarning("No Selection", "Please select a remote file to download.")
            return

        item_text = self.remote_tree.item(selected_item[0], "text")
        if item_text.startswith("📁 "):
            messagebox.showinfo("Not Supported", "Directory transfers are not supported. Please select individual files.")
            return
            
        clean_name = item_text[2:] if item_text.startswith("📄 ") else item_text
        
        separator = "" if self.current_remote_dir.endswith("/") else "/"
        remote_filepath = f"{self.current_remote_dir}{separator}{clean_name}"
        local_filepath = os.path.join(self.current_local_dir, clean_name)

        self.start_transfer_ui("Downloading file...")

        threading.Thread(
            target=self.bg_download, 
            args=(remote_filepath, local_filepath), 
            daemon=True
        ).start()

    def bg_download(self, remote_path, local_path):
        """Worker thread executing secure file transfer from SFTP to local path."""
        try:
            remote_stat = self.sftp_client.stat(remote_path)
            total_size = remote_stat.st_size

            def callback(transferred, total):
                progress = int((transferred / total_size) * 100) if total_size > 0 else 100
                self.after(0, lambda p=progress: self.update_transfer_progress(p))

            self.sftp_client.get(remote_path, local_path, callback=callback)
            self.after(0, self.on_transfer_complete, "Download successful", True)
        except Exception as e:
            self.after(0, self.on_transfer_complete, f"Download failed: {e}", False)

    # --- Transfer UI Orchestrators ---

    def start_transfer_ui(self, label_text):
        """Configures controls to block parallel processes and shows progress bar."""
        self.log(label_text)
        self.upload_btn.config(state=tk.DISABLED)
        self.download_btn.config(state=tk.DISABLED)
        self.conn_btn.config(state=tk.DISABLED)
        self.progress_bar.pack(side=tk.RIGHT, padx=5)
        self.progress_bar["value"] = 0

    def update_transfer_progress(self, progress_pct):
        """Thread-safe visual progression updates."""
        self.progress_bar["value"] = progress_pct
        self.status_label.config(text=f"⚙️ Action transferring: {progress_pct}% complete...")

    def on_transfer_complete(self, message, is_success):
        """Resets application status bars and lists safely on UI completion."""
        self.progress_bar.pack_forget()
        self.upload_btn.config(state=tk.NORMAL)
        self.download_btn.config(state=tk.NORMAL)
        self.conn_btn.config(state=tk.NORMAL)

        if is_success:
            self.log(message)
            self.update_local_list()
            self.update_remote_list()
        else:
            self.log(message, is_error=True)
            messagebox.showerror("Transfer Error", message)

    # --- UI Helper & Dialog Elements ---

    @staticmethod
    def format_size(bytes_size):
        """Utility for styling raw bytes into human-readable filesizes."""
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if bytes_size < 1024.0:
                return f"{bytes_size:.1f} {unit}" if unit != "B" else f"{bytes_size} B"
            bytes_size /= 1024.0
        return f"{bytes_size:.1f} PB"

    def simple_prompt_modal(self, title, message):
        """Custom popup modal prompt returning user string input (replaces tk simpledialog)."""
        prompt_window = tk.Toplevel(self)
        prompt_window.title(title)
        prompt_window.geometry("320x130")
        prompt_window.resizable(False, False)
        prompt_window.transient(self)
        prompt_window.grab_set()

        # Center in parent window positioning context
        x = self.winfo_x() + (self.winfo_width() // 2) - 160
        y = self.winfo_y() + (self.winfo_height() // 2) - 65
        prompt_window.geometry(f"+{x}+{y}")

        label = ttk.Label(prompt_window, text=message, padding=10)
        label.pack(fill=tk.X)

        entry = ttk.Entry(prompt_window)
        entry.pack(fill=tk.X, padx=10, pady=(0, 10))
        entry.focus_set()

        output_data = {"value": None}

        def on_confirm():
            output_data["value"] = entry.get().strip()
            prompt_window.destroy()

        def on_cancel():
            prompt_window.destroy()

        btn_frame = ttk.Frame(prompt_window, padding=5)
        btn_frame.pack(fill=tk.X)
        
        ttk.Button(btn_frame, text="OK", command=on_confirm).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text="Cancel", command=on_cancel).pack(side=tk.RIGHT, padx=5)

        entry.bind("<Return>", lambda e: on_confirm())
        entry.bind("<Escape>", lambda e: on_cancel())

        self.wait_window(prompt_window)
        return output_data["value"]


if __name__ == "__main__":
    app = SFTPApp()
    app.mainloop()