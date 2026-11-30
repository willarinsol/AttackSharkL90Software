import json
import os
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


class L90Controller(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Attack Shark L90 — Custom Audio Studio")
        self.geometry("800x520")
        self.resizable(False, False)

        self.sliders = {}
        self.value_labels = {}

        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(16, 8))

        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left")

        ctk.CTkLabel(
            title_box, text="ATTACK SHARK L90 STUDIO", font=("Segoe UI", 20, "bold")
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_box,
            text="Hardware: C-Media USB Audio (VID_0D8C & PID_0371)",
            font=("Segoe UI", 11),
            text_color="#4ADE80",
        ).pack(anchor="w")

        right_header = ctk.CTkFrame(header, fg_color="transparent")
        right_header.pack(side="right")

        self.preset_var = ctk.StringVar(value="Flat (Default)")
        self.preset_menu = ctk.CTkOptionMenu(
            right_header,
            variable=self.preset_var,
            values=list(PRESETS.keys()),
            command=self.apply_preset,
            width=165,
        )
        self.preset_menu.pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            right_header, text="Reset", width=70, fg_color="#374151", command=self.reset_all
        ).pack(side="left")

        # Controls Row (Preamp + Virtual 7.1)
        top_controls = ctk.CTkFrame(self)
        top_controls.pack(fill="x", padx=20, pady=8)

        ctk.CTkLabel(top_controls, text="Preamp Gain:").pack(side="left", padx=(14, 6))
        self.preamp_slider = ctk.CTkSlider(
            top_controls,
            from_=-12,
            to=12,
            number_of_steps=48,
            width=200,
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
        self.surround_switch.pack(side="right", padx=14, pady=12)

        # 10-Band EQ Sliders
        eq_frame = ctk.CTkFrame(self)
        eq_frame.pack(fill="both", expand=True, padx=20, pady=10)

        for idx, freq in enumerate(BANDS):
            col = ctk.CTkFrame(eq_frame, fg_color="transparent")
            col.grid(row=0, column=idx, padx=10, pady=14, sticky="ns")

            val_lbl = ctk.CTkLabel(col, text="0 dB", font=("Segoe UI", 11))
            val_lbl.pack(pady=(0, 6))
            self.value_labels[freq] = val_lbl

            slider = ctk.CTkSlider(
                col,
                from_=-12,
                to=12,
                number_of_steps=24,
                orientation="vertical",
                height=220,
                command=lambda val, f=freq: self.on_band_change(f, val),
            )
            slider.set(0)
            slider.pack()
            self.sliders[freq] = slider

            freq_text = f"{freq // 1000}k" if freq >= 1000 else f"{freq}"
            ctk.CTkLabel(col, text=f"{freq_text}Hz", font=("Segoe UI", 11, "bold")).pack(
                pady=(8, 0)
            )

        # Footer Status
        self.status_label = ctk.CTkLabel(
            self,
            text=f"Live DSP Profile: {PROFILE_PATH}",
            font=("Segoe UI", 11),
            text_color="gray",
        )
        self.status_label.pack(pady=(0, 10))

        self.load_state()
        self.sync_all()

    def on_band_change(self, freq, val):
        self.value_labels[freq].configure(text=f"{int(round(val))} dB")
        self.sync_all()

    def on_preamp_change(self, _=None):
        self.preamp_val.configure(text=f"{self.preamp_slider.get():.1f} dB")
        self.sync_all()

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

    def sync_all(self):
        preamp = round(self.preamp_slider.get(), 1)
        gains = {freq: int(round(self.sliders[freq].get())) for freq in BANDS}
        surround = self.surround_var.get()

        # 1. Write Equalizer APO profile
        lines = [
            "# Auto-generated by Attack Shark L90 Studio",
            f"Preamp: {preamp} dB",
        ]
        eq_points = [f"{freq} {gains[freq]}" for freq in BANDS]
        lines.append("GraphicEQ: " + "; ".join(eq_points))

        if surround:
            lines.extend([
                "Copy: L=0.85*L+0.25*R R=0.85*R+0.25*L",
                "Filter: ON PK Fc 180 Hz Gain 2.0 dB Q 1.2",
                "Filter: ON PK Fc 6500 Hz Gain 2.5 dB Q 1.5",
            ])

        with open(PROFILE_PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

        # 2. Save persistent UI state
        state = {
            "preset": self.preset_var.get(),
            "preamp": preamp,
            "surround": surround,
            "gains": {str(k): v for k, v in gains.items()},
        }
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)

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
        except Exception:
            pass


if __name__ == "__main__":
    app = L90Controller()
    app.mainloop()