import json
import os
import subprocess
import threading
import time
import customtkinter as ctk

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILE_PATH = r"C:\Program Files\EqualizerAPO\config\l90_profile.txt"
STATE_PATH = os.path.join(BASE_DIR, "l90_state.json")

BANDS = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]

PRESETS = {
    "Flat (Default)": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    "FPS Footsteps": [-2, -2, 0, 1, 2, 4, 6, 7, 5, 3],
    "Bass Boost": [6, 5, 4, 2, 0, 0, 0, 1, 2, 2],
    "Vocal / Clear": [-3, -2, -1, 1, 3, 4, 4, 3, 1, 0],
    "Warm / Anti-Tinny": [2, 2, 1, 0, -1, -2, -2, -1, 1, 2],
}


def query_windows_bluetooth_battery():
    """Checks Windows PnP battery property for L90 when connected over Bluetooth."""
    ps_cmd = (
        "$devs = Get-PnpDevice -PresentOnly | Where-Object { $_.FriendlyName -like '*L90*' }; "
        "foreach ($d in $devs) { "
        "  $p = Get-PnpDeviceProperty -InstanceId $d.InstanceId "
        "       -KeyName '{104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2' -ErrorAction SilentlyContinue; "
        "  if ($p -and $null -ne $p.Data) { Write-Output $p.Data; break } "
        "}"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        out = res.stdout.strip()
        if out.isdigit():
            return int(out)
    except Exception:
        pass
    return None


class L90Controller(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Attack Shark L90 — Custom Audio & Mic Studio")
        self.geometry("820x580")
        self.resizable(False, False)

        self.sliders = {}
        self.value_labels = {}
        self.used_hours = 0.0
        self.bt_battery = None
        self._running = True

        # --- TOP HEADER & LIVE BATTERY BADGE ---
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(14, 6))

        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left")

        ctk.CTkLabel(
            title_box, text="ATTACK SHARK L90 STUDIO", font=("Segoe UI", 20, "bold")
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_box,
            text="C-Media USB Audio (VID_0D8C & PID_0371) • Dual-Stream APO",
            font=("Segoe UI", 11),
            text_color="#4ADE80",
        ).pack(anchor="w")

        # Battery Badge in Header
        self.bat_badge = ctk.CTkFrame(header, corner_radius=8)
        self.bat_badge.pack(side="right", padx=4)
        self.bat_header_lbl = ctk.CTkLabel(
            self.bat_badge,
            text="🔋 Battery: Calculating...",
            font=("Segoe UI", 12, "bold"),
            padx=12,
            pady=6,
        )
        self.bat_header_lbl.pack()

        # --- TABVIEW ---
        self.tabs = ctk.CTkTabview(self, width=780, height=455)
        self.tabs.pack(padx=20, pady=(4, 8), fill="both", expand=True)

        self.tab_audio = self.tabs.add("🎧 Headphones EQ")
        self.tab_mic = self.tabs.add("🎙️ Microphone DSP")
        self.tab_bat = self.tabs.add("🔋 Battery & Power")

        self.build_audio_tab()
        self.build_mic_tab()
        self.build_battery_tab()

        # Footer Status
        self.status_label = ctk.CTkLabel(
            self,
            text=f"DSP Output: {PROFILE_PATH}",
            font=("Segoe UI", 11),
            text_color="gray",
        )
        self.status_label.pack(pady=(0, 8))

        self.load_state()
        self.sync_all()
        self.update_battery_ui()

        # Start background battery & runtime tracker thread
        threading.Thread(target=self.battery_worker, daemon=True).start()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ================= TAB 1: HEADPHONES =================
    def build_audio_tab(self):
        preset_bar = ctk.CTkFrame(self.tab_audio, fg_color="transparent")
        preset_bar.pack(fill="x", padx=10, pady=(6, 4))

        ctk.CTkLabel(preset_bar, text="Sound Profile:", font=("Segoe UI", 12, "bold")).pack(
            side="left", padx=(4, 8)
        )
        self.preset_var = ctk.StringVar(value="Flat (Default)")
        self.preset_menu = ctk.CTkOptionMenu(
            preset_bar,
            variable=self.preset_var,
            values=list(PRESETS.keys()),
            command=self.apply_preset,
            width=180,
        )
        self.preset_menu.pack(side="left")

        ctk.CTkButton(
            preset_bar, text="Reset EQ", width=85, fg_color="#374151", command=self.reset_all
        ).pack(side="right", padx=4)

        top_controls = ctk.CTkFrame(self.tab_audio)
        top_controls.pack(fill="x", padx=10, pady=6)

        ctk.CTkLabel(top_controls, text="Preamp Gain:").pack(side="left", padx=(14, 6))
        self.preamp_slider = ctk.CTkSlider(
            top_controls,
            from_=-12,
            to=12,
            number_of_steps=48,
            width=190,
            command=self.on_preamp_change,
        )
        self.preamp_slider.set(0)
        self.preamp_slider.pack(side="left", padx=6)

        self.preamp_val = ctk.CTkLabel(top_controls, text="0.0 dB", width=55)
        self.preamp_val.pack(side="left")

        self.surround_var = ctk.BooleanVar(value=False)
        self.surround_switch = ctk.CTkSwitch(
            top_controls,
            text="Virtual 7.1 Spatial Surround",
            variable=self.surround_var,
            command=self.sync_all,
        )
        self.surround_switch.pack(side="right", padx=14, pady=10)

        eq_frame = ctk.CTkFrame(self.tab_audio)
        eq_frame.pack(fill="both", expand=True, padx=10, pady=6)

        for idx, freq in enumerate(BANDS):
            col = ctk.CTkFrame(eq_frame, fg_color="transparent")
            col.grid(row=0, column=idx, padx=8, pady=10, sticky="ns")

            val_lbl = ctk.CTkLabel(col, text="0 dB", font=("Segoe UI", 11))
            val_lbl.pack(pady=(0, 4))
            self.value_labels[freq] = val_lbl

            slider = ctk.CTkSlider(
                col,
                from_=-12,
                to=12,
                number_of_steps=24,
                orientation="vertical",
                height=195,
                command=lambda val, f=freq: self.on_band_change(f, val),
            )
            slider.set(0)
            slider.pack()
            self.sliders[freq] = slider

            freq_text = f"{freq // 1000}k" if freq >= 1000 else f"{freq}"
            ctk.CTkLabel(col, text=f"{freq_text}Hz", font=("Segoe UI", 11, "bold")).pack(
                pady=(6, 0)
            )

    # ================= TAB 2: MICROPHONE =================
    def build_mic_tab(self):
        mic_card = ctk.CTkFrame(self.tab_mic)
        mic_card.pack(fill="x", padx=16, pady=14)

        ctk.CTkLabel(
            mic_card, text="Microphone Gain & Mute", font=("Segoe UI", 15, "bold")
        ).pack(anchor="w", padx=16, pady=(12, 8))

        gain_row = ctk.CTkFrame(mic_card, fg_color="transparent")
        gain_row.pack(fill="x", padx=16, pady=6)

        ctk.CTkLabel(gain_row, text="Mic Boost (dB):").pack(side="left", padx=(0, 10))
        self.mic_gain_slider = ctk.CTkSlider(
            gain_row,
            from_=-12,
            to=20,
            number_of_steps=64,
            width=260,
            command=self.on_mic_gain_change,
        )
        self.mic_gain_slider.set(0)
        self.mic_gain_slider.pack(side="left", padx=6)

        self.mic_gain_val = ctk.CTkLabel(gain_row, text="0.0 dB", width=65)
        self.mic_gain_val.pack(side="left")

        self.mic_mute_var = ctk.BooleanVar(value=False)
        self.mic_mute_switch = ctk.CTkSwitch(
            gain_row,
            text="Hard Mute Mic",
            progress_color="#EF4444",
            variable=self.mic_mute_var,
            command=self.sync_all,
        )
        self.mic_mute_switch.pack(side="right", padx=8)

        # Voice Processing Card
        dsp_card = ctk.CTkFrame(self.tab_mic)
        dsp_card.pack(fill="x", padx=16, pady=8)

        ctk.CTkLabel(
            dsp_card, text="Voice Clarity & Noise Filtering", font=("Segoe UI", 15, "bold")
        ).pack(anchor="w", padx=16, pady=(12, 8))

        self.mic_rumble_var = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(
            dsp_card,
            text="Low-Cut Rumble Filter (Removes AC, fan hum & desk bumps below 85 Hz)",
            variable=self.mic_rumble_var,
            command=self.sync_all,
        ).pack(anchor="w", padx=16, pady=6)

        self.mic_clarity_var = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(
            dsp_card,
            text="Broadcast Vocal Presence (+3.5 dB crispness at 3.5 kHz & 6 kHz)",
            variable=self.mic_clarity_var,
            command=self.sync_all,
        ).pack(anchor="w", padx=16, pady=(6, 14))

        ctk.CTkLabel(
            self.tab_mic,
            text="Tip: Changes apply directly to 'Microphone L90' in Discord, OBS, and in-game voice chat.",
            font=("Segoe UI", 11),
            text_color="gray",
        ).pack(anchor="w", padx=20, pady=6)

    # ================= TAB 3: BATTERY =================
    def build_battery_tab(self):
        bat_card = ctk.CTkFrame(self.tab_bat)
        bat_card.pack(fill="x", padx=16, pady=14)

        ctk.CTkLabel(
            bat_card, text="Attack Shark L90 Power & Battery Status", font=("Segoe UI", 15, "bold")
        ).pack(anchor="w", padx=16, pady=(12, 4))

        self.bat_mode_lbl = ctk.CTkLabel(
            bat_card,
            text="Mode: 2.4GHz Wireless Dongle (Smart Session Estimator)",
            font=("Segoe UI", 12),
            text_color="#60A5FA",
        )
        self.bat_mode_lbl.pack(anchor="w", padx=16, pady=(0, 10))

        self.bat_progress = ctk.CTkProgressBar(bat_card, width=480, height=18)
        self.bat_progress.set(1.0)
        self.bat_progress.pack(anchor="w", padx=16, pady=6)

        self.bat_detail_lbl = ctk.CTkLabel(
            bat_card,
            text="100% Remaining (~35.0 hrs left)",
            font=("Segoe UI", 13, "bold"),
        )
        self.bat_detail_lbl.pack(anchor="w", padx=16, pady=(4, 12))

        ctrl_card = ctk.CTkFrame(self.tab_bat)
        ctrl_card.pack(fill="x", padx=16, pady=8)

        self.rgb_on_var = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(
            ctrl_card,
            text="Headset RGB Lighting Enabled (15h rated life vs. 35h with RGB Off)",
            variable=self.rgb_on_var,
            command=self.on_rgb_toggle,
        ).pack(anchor="w", padx=16, pady=(14, 10))

        btn_row = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(4, 14))

        ctk.CTkButton(
            btn_row,
            text="⚡ I Just Charged It (Reset to 100%)",
            fg_color="#16A34A",
            hover_color="#15803D",
            command=self.reset_battery_timer,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            btn_row,
            text="🔄 Check Bluetooth Battery Now",
            fg_color="#374151",
            command=self.manual_bt_check,
        ).pack(side="left")

        ctk.CTkLabel(
            self.tab_bat,
            text="Note: The L90 2.4GHz dongle does not send hardware voltage packets, so 2.4G mode tracks active\n"
                 "app runtime. Switching to Bluetooth automatically displays Windows' live hardware percentage.",
            font=("Segoe UI", 11),
            text_color="gray",
            justify="left",
        ).pack(anchor="w", padx=20, pady=8)

    # ================= LOGIC & SYNC =================
    def on_band_change(self, freq, val):
        self.value_labels[freq].configure(text=f"{int(round(val))} dB")
        self.sync_all()

    def on_preamp_change(self, _=None):
        self.preamp_val.configure(text=f"{self.preamp_slider.get():.1f} dB")
        self.sync_all()

    def on_mic_gain_change(self, _=None):
        self.mic_gain_val.configure(text=f"{self.mic_gain_slider.get():.1f} dB")
        self.sync_all()

    def on_rgb_toggle(self):
        self.update_battery_ui()
        self.sync_all()

    def reset_battery_timer(self):
        self.used_hours = 0.0
        self.update_battery_ui()
        self.sync_all()

    def manual_bt_check(self):
        self.bt_battery = query_windows_bluetooth_battery()
        self.update_battery_ui()

    def apply_preset(self, preset_name):
        gains = PRESETS[preset_name]
        for freq, gain in zip(BANDS, gains):
            self.sliders[freq].set(gain)
            self.value_labels[freq].configure(text=f"{gain} dB")
        self.sync_all()

    def reset_all(self):
        self.preset_var.set("Flat (Default)")
        self.preamp_slider.set(0)
        self.preamp_val.configure(text="0.0 dB")
        self.surround_var.set(False)
        self.apply_preset("Flat (Default)")

    def update_battery_ui(self):
        if self.bt_battery is not None:
            pct = max(0, min(100, self.bt_battery))
            self.bat_mode_lbl.configure(
                text="Mode: Bluetooth Connected (Live Windows Hardware Telemetry)",
                text_color="#4ADE80",
            )
            self.bat_progress.set(pct / 100.0)
            self.bat_detail_lbl.configure(text=f"{pct}% Hardware Battery Remaining")
            self.bat_header_lbl.configure(text=f"🔋 BT: {pct}%")
        else:
            max_hours = 15.0 if self.rgb_on_var.get() else 35.0
            rem_hours = max(0.0, max_hours - self.used_hours)
            pct = int(round((rem_hours / max_hours) * 100))
            self.bat_mode_lbl.configure(
                text="Mode: 2.4GHz Wireless Dongle (Smart Session Estimator)",
                text_color="#60A5FA",
            )
            self.bat_progress.set(pct / 100.0)
            self.bat_detail_lbl.configure(
                text=f"~{pct}% Estimated ({rem_hours:.1f} hrs left of {int(max_hours)}h cycle)"
            )
            self.bat_header_lbl.configure(text=f"🔋 ~{pct}% ({rem_hours:.1f}h)")

    def battery_worker(self):
        last_tick = time.time()
        while self._running:
            self.bt_battery = query_windows_bluetooth_battery()
            now = time.time()
            elapsed_hours = (now - last_tick) / 3600.0
            last_tick = now

            if self.bt_battery is None:
                self.used_hours += elapsed_hours

            self.after(0, self.update_battery_ui)
            self.after(0, self.sync_all)
            time.sleep(30)

    def sync_all(self):
        preamp = round(self.preamp_slider.get(), 1)
        gains = {freq: int(round(self.sliders[freq].get())) for freq in BANDS}
        surround = self.surround_var.get()

        mic_gain = round(self.mic_gain_slider.get(), 1)
        mic_mute = self.mic_mute_var.get()
        mic_rumble = self.mic_rumble_var.get()
        mic_clarity = self.mic_clarity_var.get()

        # 1. Write Dual-Stream Equalizer APO Profile (Headphones + Mic separated)
        lines = [
            "# Auto-generated by Attack Shark L90 Studio",
            "",
            "# --- PLAYBACK STREAM (HEADPHONES) ---",
            "Device: Headphones L90",
            f"Preamp: {preamp} dB",
            "GraphicEQ: " + "; ".join(f"{freq} {gains[freq]}" for freq in BANDS),
        ]

        if surround:
            lines.extend([
                "Copy: L=0.85*L+0.25*R R=0.85*R+0.25*L",
                "Filter: ON PK Fc 180 Hz Gain 2.0 dB Q 1.2",
                "Filter: ON PK Fc 6500 Hz Gain 2.5 dB Q 1.5",
            ])

        lines.extend([
            "",
            "# --- CAPTURE STREAM (MICROPHONE) ---",
            "Device: Microphone L90",
            f"Preamp: {-120.0 if mic_mute else mic_gain} dB",
        ])

        if mic_rumble:
            lines.append("Filter: ON HPQ Fc 85 Hz Q 0.707")
        if mic_clarity:
            lines.extend([
                "Filter: ON PK Fc 3500 Hz Gain 3.5 dB Q 1.4",
                "Filter: ON PK Fc 6000 Hz Gain 2.5 dB Q 1.4",
            ])

        # Reset Device target back to all so any trailing rules stay clean
        lines.append("\nDevice: all\n")

        try:
            with open(PROFILE_PATH, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
        except Exception as e:
            self.status_label.configure(text=f"Write error: {e}", text_color="#EF4444")

        # 2. Save State JSON
        state = {
            "preset": self.preset_var.get(),
            "preamp": preamp,
            "surround": surround,
            "gains": {str(k): v for k, v in gains.items()},
            "mic_gain": mic_gain,
            "mic_mute": mic_mute,
            "mic_rumble": mic_rumble,
            "mic_clarity": mic_clarity,
            "used_hours": round(self.used_hours, 4),
            "rgb_on": self.rgb_on_var.get(),
        }
        try:
            with open(STATE_PATH, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
        except Exception:
            pass

    def load_state(self):
        if not os.path.exists(STATE_PATH):
            return
        try:
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                state = json.load(f)
            self.preset_var.set(state.get("preset", "Flat (Default)"))
            preamp = float(state.get("preamp", 0.0))
            self.preamp_slider.set(preamp)
            self.preamp_val.configure(text=f"{preamp:.1f} dB")
            self.surround_var.set(bool(state.get("surround", False)))

            saved_gains = state.get("gains", {})
            for freq in BANDS:
                g = int(saved_gains.get(str(freq), 0))
                self.sliders[freq].set(g)
                self.value_labels[freq].configure(text=f"{g} dB")

            mic_gain = float(state.get("mic_gain", 0.0))
            self.mic_gain_slider.set(mic_gain)
            self.mic_gain_val.configure(text=f"{mic_gain:.1f} dB")
            self.mic_mute_var.set(bool(state.get("mic_mute", False)))
            self.mic_rumble_var.set(bool(state.get("mic_rumble", True)))
            self.mic_clarity_var.set(bool(state.get("mic_clarity", False)))

            self.used_hours = float(state.get("used_hours", 0.0))
            self.rgb_on_var.set(bool(state.get("rgb_on", False)))
        except Exception:
            pass

    def on_close(self):
        self._running = False
        self.sync_all()
        self.destroy()


if __name__ == "__main__":
    app = L90Controller()
    app.mainloop()