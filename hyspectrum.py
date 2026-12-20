#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.signal import savgol_filter

# ================== BEÁLLÍTÁSOK ==================
FORRAS_MAPPA = r"C:\seti\hydrogen"
KIMENETI_KEP = r"C:\seti\hydrogen\osszes_gorbe_egyben.png"
MELYIK_OSZLOP = "power_linear"

# Simítás (ha teljesen nyers, szűretlen vonalat szeretnél, állítsd False-ra)
SIMITAS_BE = True
# =================================================

F0_HZ = 1420405751.786
C_KMS = 299792.458

csv_fajlok = []
for f in os.listdir(FORRAS_MAPPA):
    if f.endswith(".csv") and not f.startswith("_") and "baseline" not in f.lower():
        match_ido = re.search(r"(\d{8})_(\d{4,6})", f)
        if match_ido:
            d_str = match_ido.group(1)
            t_str = match_ido.group(2).ljust(6, "0")
            idobelyeg = int(d_str + t_str)
            datum_ido = f"{d_str[:4]}-{d_str[4:6]}-{d_str[6:8]} {t_str[:2]}:{t_str[2:4]}"
        else:
            teljes_ut = os.path.join(FORRAS_MAPPA, f)
            idobelyeg = int(os.path.getmtime(teljes_ut))
            datum_ido = f
        csv_fajlok.append((idobelyeg, datum_ido, f))

if not csv_fajlok:
    print(f"❌ Nem található CSV fájl itt: {FORRAS_MAPPA}")
    exit()

csv_fajlok.sort(key=lambda x: x[0])
darab = len(csv_fajlok)
print(f"📊 Összesen {darab} db fájl feldolgozása...")

cmap = plt.get_cmap("jet")
fig, ax = plt.subplots(figsize=(15, 7.5), facecolor="#0c0d0d")
ax.set_facecolor("#111314")

vonalak = []

for idx, (_, datum_ido, f_nev) in enumerate(csv_fajlok):
    try:
        df = pd.read_csv(os.path.join(FORRAS_MAPPA, f_nev), sep=",")
        df.columns = df.columns.str.strip()
        df = df.sort_values(by="frequency_hz")

        if "timestamp_utc" in df.columns and len(df) > 0:
            ts_raw = str(df["timestamp_utc"].iloc[0])
            if "T" in ts_raw:
                datum_ido = ts_raw[:16].replace("T", " ")

        f_hz = df["frequency_hz"].values
        y_val = df[MELYIK_OSZLOP].values

        seb = C_KMS * (F0_HZ - f_hz) / F0_HZ
        s_idx = np.argsort(seb)
        x_v, y_v = seb[s_idx], y_val[s_idx]

        if SIMITAS_BE and len(y_v) > 20:
            y_plot = savgol_filter(y_v, window_length=11, polyorder=3)
        else:
            y_plot = y_v

        szin = cmap(idx / (darab - 1)) if darab > 1 else cmap(0.5)
        med_val = float(np.median(y_plot))
        cimke = f"#{idx+1:02d} | {datum_ido} (Med: {med_val:.2f})"

        l, = ax.plot(x_v, y_plot, color=szin, linewidth=1.3, alpha=0.75, label=cimke)
        vonalak.append(l)
    except Exception as e:
        print(f"⚠️ Hiba a fájl olvasásakor ({f_nev}): {e}")

ll = ax.axvline(0, color="#ff3333", linestyle=":", linewidth=1.4, label="Nyugvó HI (0 km/s)")
vonalak.append(ll)

ax.set_xlabel("Radiális Sebesség [km/s]", color="#cccccc", fontsize=11)
ax.set_ylabel(f"Nyers Jelszint ({MELYIK_OSZLOP})", color="#cccccc", fontsize=11)
ax.set_title(f"Összes mérés egy grafikonon ({darab} db fájl) – {FORRAS_MAPPA}", color="#ffffff", fontsize=12, pad=12)
ax.grid(True, color="#343434", linestyle="--", linewidth=0.5)
ax.tick_params(colors="#cccccc", labelsize=9)

oszlopok = max(1, (len(vonalak) + 34) // 35)
ax.legend(
    vonalak, [v.get_label() for v in vonalak],
    bbox_to_anchor=(1.02, 1.0), loc="upper left",
    ncol=oszlopok, facecolor="#111314", edgecolor="#343434",
    labelcolor="#cccccc", fontsize=7.5
)

plt.tight_layout()
plt.savefig(KIMENETI_KEP, dpi=180, bbox_inches="tight", facecolor="#0c0d0d")
plt.close(fig)
print(f"✅ Kész! Mentve ide: {KIMENETI_KEP}")
