#!/usr/bin/env python3
"""Desktop app: set the processor parameters, press Start, see power, energy and the
energy-delay trade-off.

    python app.py

Uses only tkinter (part of standard Python on Windows/macOS) and matplotlib.
"""
from __future__ import annotations

import csv
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from energy_model import (WORKLOADS, Processor, Workload, dvfs_curve,  # noqa: E402
                          evaluate, optimum)

C1, C2, C3, C4 = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID, BAD = "#191919", "#666666", "#e6e6e6", "#c0392b"
UI_FONT = "Segoe UI" if sys.platform.startswith("win") else "Noto Sans Georgian"

DEFAULTS = dict(workload="integer", v=1.00, auto=True, f=3.00, a=0.15, t=50, cpi=1.0, n="1e9")


class Slider(ttk.Frame):
    """Label + slider + value box. The value box can be typed into."""

    def __init__(self, parent, text, frm, to, step, value, unit, fmt="{:.2f}", on_change=None):
        super().__init__(parent)
        self.fmt, self.step, self.on_change = fmt, step, on_change
        self.var = tk.DoubleVar(value=value)
        self.text = tk.StringVar(value=fmt.format(value))
        ttk.Label(self, text=text).grid(row=0, column=0, sticky="w")
        box = ttk.Frame(self)
        box.grid(row=0, column=1, sticky="e")
        self.entry = ttk.Entry(box, textvariable=self.text, width=7, justify="right")
        self.entry.pack(side="left")
        ttk.Label(box, text=unit, width=4).pack(side="left", padx=(3, 0))
        self.scale = ttk.Scale(self, from_=frm, to=to, variable=self.var, command=self._moved)
        self.scale.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 8))
        self.columnconfigure(0, weight=1)
        self.entry.bind("<Return>", self._typed)
        self.entry.bind("<FocusOut>", self._typed)
        self.frm, self.to = frm, to

    def _moved(self, _=None):
        v = round(self.var.get() / self.step) * self.step
        self.text.set(self.fmt.format(v))
        if self.on_change:
            self.on_change()

    def _typed(self, _=None):
        try:
            v = float(self.text.get().replace(",", "."))
        except ValueError:
            v = self.var.get()
        v = min(max(v, self.frm), self.to)
        self.set(v)

    def get(self) -> float:
        return float(self.fmt.format(round(self.var.get() / self.step) * self.step))

    def set(self, v: float):
        self.var.set(v)
        self.text.set(self.fmt.format(v))
        if self.on_change:
            self.on_change()

    def enable(self, on: bool):
        state = "normal" if on else "disabled"
        self.scale.state(["!disabled"] if on else ["disabled"])
        self.entry.configure(state=state)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("პროცესორის ენერგიის მოხმარების შეფასება — CPU Power & Energy Estimator")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(1360, int(sw * 0.95)), min(860, int(sh * 0.9))
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 3)}")
        self.minsize(1000, 640)
        self.cpu = Processor()
        self.history: list[dict] = []
        self._style()
        self._build()
        self.update_fmax()
        self.start()

    # ------------------------------------------------------------------ UI
    def _style(self):
        s = ttk.Style(self)
        if "clam" in s.theme_names():
            s.theme_use("clam")
        self.configure(bg="#f7f7f5")
        s.configure(".", font=(UI_FONT, 10), background="#f7f7f5")
        s.configure("Card.TFrame", background="white", relief="solid", borderwidth=1)
        s.configure("Card.TLabel", background="white")
        s.configure("H.TLabel", font=(UI_FONT, 11, "bold"))
        s.configure("Title.TLabel", font=(UI_FONT, 15, "bold"))
        s.configure("Sub.TLabel", foreground=INK2)
        s.configure("K.TLabel", background="white", foreground=INK2, font=(UI_FONT, 9))
        s.configure("V.TLabel", background="white", font=(UI_FONT, 15, "bold"))
        s.configure("Start.TButton", font=(UI_FONT, 11, "bold"), padding=(10, 8),
                    foreground="white", background=C1)
        s.map("Start.TButton", background=[("active", "#1c66bb")])
        s.configure("Treeview", rowheight=22, font=(UI_FONT, 9))
        s.configure("Treeview.Heading", font=(UI_FONT, 9, "bold"))

    def _build(self):
        head = ttk.Frame(self, padding=(16, 10, 16, 0))
        head.pack(fill="x")
        ttk.Label(head, text="პროცესორის ენერგიის მოხმარების შეფასება", style="Title.TLabel").pack(anchor="w")
        ttk.Label(head, text="Dynamic + Static Power · DVFS · Energy–Delay Trade-off.  "
                             "დააყენეთ პარამეტრები და დააჭირეთ Start-ს.", style="Sub.TLabel").pack(anchor="w")

        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        # ---------------- left: parameters
        left = ttk.Frame(body, padding=12, style="Card.TFrame")
        left.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        inner = ttk.Frame(left)
        inner.pack(fill="both", expand=True)
        ttk.Label(inner, text="პარამეტრები", style="H.TLabel").pack(anchor="w", pady=(0, 8))

        ttk.Label(inner, text="დატვირთვის ტიპი (Workload)").pack(anchor="w")
        self.workload = tk.StringVar(value=DEFAULTS["workload"])
        names = list(WORKLOADS) + ["custom"]
        cb = ttk.Combobox(inner, textvariable=self.workload, values=names, state="readonly", width=28)
        cb.pack(fill="x", pady=(2, 10))
        cb.bind("<<ComboboxSelected>>", self.apply_preset)

        self.v = Slider(inner, "ძაბვა V (Voltage)", 0.40, 1.20, 0.01, DEFAULTS["v"], "V",
                        on_change=self.update_fmax)
        self.v.pack(fill="x")
        self.auto = tk.BooleanVar(value=DEFAULTS["auto"])
        ttk.Checkbutton(inner, text="f = f_max(V)  (DVFS: სიხშირე ძაბვას მიჰყვება)",
                        variable=self.auto, command=self.update_fmax).pack(anchor="w", pady=(0, 6))
        self.f = Slider(inner, "სიხშირე f (Frequency)", 0.10, 4.00, 0.01, DEFAULTS["f"], "GHz")
        self.f.pack(fill="x")
        self.fmax_lbl = ttk.Label(inner, style="Sub.TLabel")
        self.fmax_lbl.pack(anchor="w", pady=(0, 8))
        self.a = Slider(inner, "Activity Factor α", 0.01, 0.50, 0.01, DEFAULTS["a"], "",
                        on_change=self.mark_custom)
        self.a.pack(fill="x")
        self.t = Slider(inner, "ტემპერატურა T", 25, 100, 1, DEFAULTS["t"], "°C", fmt="{:.0f}")
        self.t.pack(fill="x")
        self.cpi = Slider(inner, "CPI (ციკლი ინსტრუქციაზე)", 0.5, 4.0, 0.1, DEFAULTS["cpi"], "",
                          fmt="{:.1f}", on_change=self.mark_custom)
        self.cpi.pack(fill="x")

        row = ttk.Frame(inner)
        row.pack(fill="x", pady=(0, 12))
        ttk.Label(row, text="ინსტრუქციების რაოდენობა N").pack(side="left")
        self.n = tk.StringVar(value=DEFAULTS["n"])
        ttk.Entry(row, textvariable=self.n, width=9, justify="right").pack(side="right")

        ttk.Button(inner, text="▶  Start — გამოთვლა", style="Start.TButton",
                   command=self.start).pack(fill="x", pady=(4, 6))
        btns = ttk.Frame(inner)
        btns.pack(fill="x")
        ttk.Button(btns, text="Reset", command=self.reset).pack(side="left", expand=True, fill="x", padx=(0, 3))
        ttk.Button(btns, text="ისტორიის გასუფთავება", command=self.clear_history).pack(
            side="left", expand=True, fill="x", padx=(3, 0))
        ttk.Button(inner, text="ისტორიის შენახვა CSV-ში", command=self.export).pack(fill="x", pady=(6, 0))

        formula = ("P_dyn = α·C·V²·f\nP_static = V·I_leak(V,T)\nf_max = K·(V−Vth)^1.3 / V\n"
                   "t = N·CPI / f\nE = (P_dyn + P_static)·t\nEDP = E·t")
        ttk.Label(inner, text=formula, font=("Consolas", 9), foreground=INK, background="#f3f3f1",
                  padding=8, justify="left").pack(fill="x", pady=(14, 0))
        self.bind("<Return>", lambda e: self.start())

        # ---------------- right: results
        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(2, weight=1)

        tiles = ttk.Frame(right)
        tiles.grid(row=0, column=0, sticky="ew")
        self.tile = {}
        for i, (key, title, unit) in enumerate((
                ("pd", "P_dyn", "W"), ("ps", "P_static", "W"), ("pt", "P_total", "W"),
                ("tm", "დრო (time)", "s"), ("en", "ენერგია E", "J"), ("edp", "EDP", "J·s"))):
            card = ttk.Frame(tiles, style="Card.TFrame", padding=(10, 6))
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 6, 0))
            tiles.columnconfigure(i, weight=1)
            ttk.Label(card, text=title, style="K.TLabel").pack(anchor="w")
            val = ttk.Label(card, text="–", style="V.TLabel")
            val.pack(anchor="w")
            ttk.Label(card, text=unit, style="K.TLabel").pack(anchor="w")
            self.tile[key] = val

        self.status = tk.Label(right, text="", anchor="w", justify="left", padx=10, pady=5, font=(UI_FONT, 10))
        self.status.grid(row=1, column=0, sticky="ew", pady=8)
        self.status.bind("<Configure>", lambda e: self.status.configure(wraplength=max(200, e.width - 24)))

        chart = ttk.Frame(right, style="Card.TFrame", padding=4)
        chart.grid(row=2, column=0, sticky="nsew")
        self.fig = Figure(figsize=(9, 4.6), dpi=96, facecolor="white", layout="constrained")
        gs = self.fig.add_gridspec(2, 2, width_ratios=[1.35, 1])
        self.ax_ed = self.fig.add_subplot(gs[:, 0])
        self.ax_p = self.fig.add_subplot(gs[0, 1])
        self.ax_e = self.fig.add_subplot(gs[1, 1])
        self.canvas = FigureCanvasTkAgg(self.fig, master=chart)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        tb = NavigationToolbar2Tk(self.canvas, chart, pack_toolbar=False)
        tb.update()
        tb.pack(fill="x")

        tables = ttk.Frame(right)
        tables.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        tables.columnconfigure(0, weight=1)
        tables.columnconfigure(1, weight=1)
        ttk.Label(tables, text="ოპტიმალური სამუშაო წერტილები", style="H.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(tables, text="გაშვებების ისტორია (შედარებისთვის)", style="H.TLabel").grid(
            row=0, column=1, sticky="w", padx=(10, 0))
        cols = ("crit", "v", "f", "t", "e", "p")
        self.opt = ttk.Treeview(tables, columns=cols, show="headings", height=5)
        for c, h, w in zip(cols, ("კრიტერიუმი", "V", "f, GHz", "t, s", "E, J", "P, W"),
                           (105, 45, 55, 55, 55, 55)):
            self.opt.heading(c, text=h)
            self.opt.column(c, width=w, minwidth=40, stretch=True, anchor="e" if c != "crit" else "w")
        self.opt.grid(row=1, column=0, sticky="ew")
        hcols = ("n", "v", "f", "a", "T", "e", "t", "ok")
        self.hist = ttk.Treeview(tables, columns=hcols, show="headings", height=5)
        for c, h, w in zip(hcols, ("#", "V", "f, GHz", "α", "T", "E, J", "t, s", "f ≤ f_max"),
                           (28, 42, 52, 40, 36, 50, 52, 62)):
            self.hist.heading(c, text=h)
            self.hist.column(c, width=w, minwidth=28, stretch=True, anchor="e")
        self.hist.grid(row=1, column=1, sticky="ew", padx=(10, 0))

    # ------------------------------------------------------------------ actions
    def update_fmax(self):
        v = self.v.get()
        fm = self.cpu.f_max(v) / 1e9
        self.fmax_lbl.configure(text=f"f_max({v:.2f} V) = {fm:.2f} GHz  — მაქსიმალური დასაშვები სიხშირე")
        auto = self.auto.get()
        self.f.enable(not auto)
        if auto:
            self.f.var.set(fm)
            self.f.text.set(f"{fm:.2f}")

    def apply_preset(self, _=None):
        wl = WORKLOADS.get(self.workload.get())
        if wl:
            self.a.set(wl.activity)
            self.cpi.set(wl.cpi)
            self.workload.set(wl.name)

    def mark_custom(self):
        wl = WORKLOADS.get(self.workload.get())
        if wl and (abs(wl.activity - self.a.get()) > 1e-9 or abs(wl.cpi - self.cpi.get()) > 1e-9):
            self.workload.set("custom")

    def reset(self):
        self.workload.set(DEFAULTS["workload"])
        self.auto.set(DEFAULTS["auto"])
        for s, k in ((self.v, "v"), (self.f, "f"), (self.a, "a"), (self.t, "t"), (self.cpi, "cpi")):
            s.set(DEFAULTS[k])
        self.n.set(DEFAULTS["n"])
        self.workload.set(DEFAULTS["workload"])
        self.update_fmax()
        self.start()

    def clear_history(self):
        self.history.clear()
        self.hist.delete(*self.hist.get_children())

    def export(self):
        if not self.history:
            messagebox.showinfo("ისტორია ცარიელია", "ჯერ დააჭირეთ Start-ს.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="runs.csv",
                                            filetypes=[("CSV", "*.csv")])
        if path:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(self.history[0]))
                w.writeheader()
                w.writerows(self.history)

    def read_inputs(self):
        try:
            n = float(self.n.get().replace(",", "."))
            if n <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("არასწორი მნიშვნელობა", "ინსტრუქციების რაოდენობა უნდა იყოს დადებითი რიცხვი (მაგ. 1e9).")
            return None
        v = self.v.get()
        f = None if self.auto.get() else self.f.get() * 1e9
        wl = Workload(self.workload.get(), n, self.cpi.get(), self.a.get())
        return wl, v, f, self.t.get()

    def start(self):
        inp = self.read_inputs()
        if inp is None:
            return
        wl, v, f, temp = inp
        r = evaluate(self.cpu, wl, v, f, temp)
        curve = dvfs_curve(self.cpu, wl, temp, steps=161)
        opts = [(label, optimum(curve, key)) for key, label in
                (("energy", "მინ. ენერგია"), ("edp", "მინ. EDP"), ("ed2p", "მინ. ED²P"), ("time", "უსწრაფესი"))]

        self.tile["pd"].configure(text=f"{r.p_dyn:.2f}")
        self.tile["ps"].configure(text=f"{r.p_static:.2f}")
        self.tile["pt"].configure(text=f"{r.p_total:.2f}")
        self.tile["tm"].configure(text=f"{r.time:.3f}")
        self.tile["en"].configure(text=f"{r.energy:.2f}")
        self.tile["edp"].configure(text=f"{r.edp:.3f}")

        best = opts[0][1]
        if r.feasible:
            saving = 100 * (1 - best.energy / r.energy) if r.energy > best.energy else 0
            msg = (f"✓ სამუშაო წერტილი დასაშვებია.  V = {v:.2f} V, f = {r.f / 1e9:.2f} GHz.  "
                   f"მინიმალური ენერგიის წერტილზე ({best.v:.2f} V) ენერგია {saving:.0f}%-ით ნაკლები იქნებოდა, "
                   f"დრო კი {best.time / r.time:.1f}-ჯერ მეტი.")
            self.status.configure(text=msg, bg="#e8f6ef", fg="#11624a")
        else:
            msg = (f"⚠ Timing violation: f = {r.f / 1e9:.2f} GHz აღემატება f_max({v:.2f} V) = "
                   f"{self.cpu.f_max(v) / 1e9:.2f} GHz-ს. რეალური წრედი ამ რეჟიმში შეცდომებს დაუშვებს.")
            self.status.configure(text=msg, bg="#fdecea", fg=BAD)

        self.opt.delete(*self.opt.get_children())
        for label, p in opts + [("მიმდინარე", r)]:
            self.opt.insert("", "end", values=(label, f"{p.v:.2f}", f"{p.f / 1e9:.2f}", f"{p.time:.3f}",
                                               f"{p.energy:.2f}", f"{p.p_total:.2f}"))

        run = dict(run=len(self.history) + 1, workload=wl.name, V=round(v, 3), f_GHz=round(r.f / 1e9, 3),
                   activity=wl.activity, T_C=temp, CPI=wl.cpi, instructions=wl.instructions,
                   P_dyn_W=round(r.p_dyn, 4), P_static_W=round(r.p_static, 4), time_s=round(r.time, 5),
                   E_J=round(r.energy, 4), EDP=round(r.edp, 5), feasible=r.feasible)
        self.history.append(run)
        self.hist.insert("", 0, values=(run["run"], f"{v:.2f}", f"{r.f / 1e9:.2f}", f"{wl.activity:.2f}",
                                        f"{temp:.0f}", f"{r.energy:.2f}", f"{r.time:.3f}",
                                        "კი" if r.feasible else "არა"))
        self.draw(r, curve, opts, wl, temp)

    # ------------------------------------------------------------------ charts
    def _style_ax(self, ax, title, xlabel, ylabel):
        ax.clear()
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color(GRID)
        ax.tick_params(colors=INK2, labelsize=8, length=0)
        ax.grid(color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.set_title(title, color=INK, fontsize=10, loc="left")
        ax.set_xlabel(xlabel, color=INK2, fontsize=8)
        ax.set_ylabel(ylabel, color=INK2, fontsize=8)

    def draw(self, r, curve, opts, wl, temp):
        ax = self.ax_ed
        self._style_ax(ax, "Energy–Delay trade-off", "execution time (s, log scale)", "energy (J)")
        ax.plot([p.time for p in curve], [p.energy for p in curve], color=C1, lw=2.2,
                label="DVFS (V and f together)")
        fm = self.cpu.f_max(r.v)
        fo = [evaluate(self.cpu, wl, r.v, fm * (0.1 + 0.9 * i / 40), temp) for i in range(41)]
        ax.plot([p.time for p in fo], [p.energy for p in fo], color=C2, lw=1.8, ls="--",
                label=f"frequency only (V = {r.v:.2f} V)")
        for i, h in enumerate(self.history[:-1]):
            ax.plot([h["time_s"]], [h["E_J"]], marker="o", ms=4, color="#bbbbbb", zorder=3,
                    ls="", label="previous runs" if i == 0 else None)
        for label, p in opts[:3]:
            ax.plot([p.time], [p.energy], marker="D", ms=7, mfc="white", mec=INK, mew=1.6, zorder=5)
            ax.annotate(f"{label.replace('მინ. ', 'min ').replace('ენერგია', 'E')}\n{p.v:.2f} V",
                        (p.time, p.energy), xytext=(8, 6), textcoords="offset points", fontsize=8, color=INK)
        ax.plot([r.time], [r.energy], marker="o", ms=11, color=C3 if r.feasible else BAD,
                mec="white", mew=2, zorder=6, label="your point")
        ax.set_xscale("log")
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g}"))
        ax.xaxis.set_minor_formatter(FuncFormatter(lambda x, _: ""))
        top = max(p.energy for p in curve)
        ax.set_ylim(0, max(top, r.energy) * 1.08)
        ax.legend(frameon=False, fontsize=8, loc="upper right")

        vs = [p.v for p in curve]
        ax = self.ax_p
        self._style_ax(ax, "Power vs voltage (f = f_max)", "supply voltage (V)", "power (W)")
        ax.fill_between(vs, 0, [p.p_static for p in curve], color=C2, alpha=0.35, lw=0)
        ax.fill_between(vs, [p.p_static for p in curve], [p.p_total for p in curve], color=C1, alpha=0.3, lw=0)
        ax.plot(vs, [p.p_static for p in curve], color=C2, lw=1.8, label="P_static")
        ax.plot(vs, [p.p_total for p in curve], color=C1, lw=1.8, label="P_total")
        ax.axvline(r.v, color=INK2, lw=1, ls=":")
        ax.legend(frameon=False, fontsize=7, loc="upper left")

        ax = self.ax_e
        self._style_ax(ax, "Energy vs voltage", "supply voltage (V)", "energy (J)")
        ax.plot(vs, [p.energy for p in curve], color=INK, lw=1.8, label="E_total")
        ax.plot(vs, [p.e_dyn for p in curve], color=C1, lw=1.8, label="E_dyn")
        ax.plot(vs, [p.e_static for p in curve], color=C2, lw=1.8, label="E_static")
        ax.axvline(r.v, color=INK2, lw=1, ls=":")
        ax.set_ylim(0)
        ax.legend(frameon=False, fontsize=7, loc="upper left")
        self.canvas.draw_idle()


if __name__ == "__main__":
    App().mainloop()
