#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import re
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.signal import savgol_filter
from astropy.io import fits
from astropy.wcs import WCS
from astropy.coordinates import SkyCoord
import astropy.units as u

# ================== BEÁLLÍTÁSOK ==================
mappa_utvonal = r"C:\seti\dataavg_radec"
baseline_utvonal = r"C:\seti\baseline.csv"
melyik_oszlop = "power_linear"
OUTPUT_KEP_DIR = r"C:\seti\kep"

REF_FITS_UTVONAL = r"C:\seti\lab_survey.fits"
SUGAR_FOK = 3.0  # 2.4m tükör -> ~6 fokos nyalábszög (sugár = 3.0 fok)

V_MIN_KMS = -145.0
V_MAX_KMS = 145.0

# FIX Y-TENGELY SKÁLÁK (A Tejút legfényesebb részeihez is igazítva)
Y_REL_MIN = 0.985     # Bal tengely alja (Relatív intenzitás)
Y_REL_MAX = 1.200     # Bal tengely teteje (Relatív intenzitás)
Y_KELVIN_MAX = 105.0  # Jobb tengely teteje [K] (a 0 K automatikusan az 1.00-ra esik)
# =================================================

os.makedirs(OUTPUT_KEP_DIR, exist_ok=True)

# 0. LÉPÉS: HI4PI 3D FITS adatkocka betöltése
ref_data, ref_wcs, ref_gal, ref_seb = None, None, None, False
if os.path.exists(REF_FITS_UTVONAL):
    print(f"🛰️ HI4PI FITS betöltése: {REF_FITS_UTVONAL}...")
    with fits.open(REF_FITS_UTVONAL, memmap=True) as hdul:
        hdu = next(h for h in hdul if h.data is not None and getattr(h.data, "size", 0) > 0)
        ref_data = np.squeeze(hdu.data)
        hdr = hdu.header
        ref_wcs = WCS(hdr)
        ref_gal = "GLON" in hdr.get("CTYPE1", "").upper()
        n_vel, _, _ = ref_data.shape
        crval3 = float(hdr.get("CRVAL3", -450.0))
        cdelt3 = float(hdr.get("CDELT3", 1.03))
        crpix3 = float(hdr.get("CRPIX3", 1.0))
        ref_seb = crval3 + (np.arange(n_vel) + 1.0 - crpix3) * cdelt3
        if np.nanmax(np.abs(ref_seb)) > 5000.0:
            ref_seb = ref_seb / 1000.0
    print(f"  ✅ FITS kész! Alak: {ref_data.shape}")

def leker_ref(ra_deg, dec_deg):
    if ref_data is None:
        return None, None
    c = SkyCoord(ra=ra_deg * u.deg, dec=dec_deg * u.deg, frame="icrs")
    lon = c.galactic.l.deg if ref_gal else c.ra.deg
    lat = c.galactic.b.deg if ref_gal else c.dec.deg
    px, py = ref_wcs.celestial.all_world2pix(lon, lat, 0)
    px, py = int(round(float(px))), int(round(float(py)))
    _, ny, nx = ref_data.shape
    if not (0 <= px < nx and 0 <= py < ny):
        return None, None
    _, cdelt_y = ref_wcs.celestial.wcs.cdelt
    pix_deg = abs(float(cdelt_y))
    r = max(1, int(np.ceil(SUGAR_FOK / pix_deg)))
    y0, y1 = max(0, py - r), min(ny, py + r + 1)
    x0, x1 = max(0, px - r), min(nx, px + r + 1)
    yy, xx = np.ogrid[y0:y1, x0:x1]
    d2 = ((xx - px) * pix_deg) ** 2 + ((yy - py) * pix_deg) ** 2
    w = np.exp(-0.5 * d2 / ((SUGAR_FOK / 1.1774) ** 2))
    w[d2 > SUGAR_FOK ** 2] = 0.0
    sub = np.array(ref_data[:, y0:y1, x0:x1], dtype=np.float32)
    sp = np.nansum(sub * w[None, :, :], axis=(1, 2)) / np.sum(w)
    mask = (ref_seb >= V_MIN_KMS) & (ref_seb <= V_MAX_KMS)
    rv, rk = ref_seb[mask], sp[mask]
    s = np.argsort(rv)
    return rv[s], rk[s]

# 1. LÉPÉS: Mester Alapvonal beolvasása
ref_df = pd.read_csv(baseline_utvonal, sep=",")
ref_df.columns = ref_df.columns.str.strip()
ref_jelszint = ref_df.sort_values(by="frequency_hz")[melyik_oszlop].values

# 2. LÉPÉS: CSV mérések feldolgozása
csv_fajlok = [os.path.join(r, f) for r, _, fs in os.walk(mappa_utvonal) for f in fs if f.endswith(".csv") and not f.startswith("_")]
print(f"Talált CSV fájlok: {len(csv_fajlok)}\n")

# Fix Kelvin alsó határ kiszámítása, hogy a 0 K pontosan az 1.00 alapvonalra essen
Y_KELVIN_MIN = -Y_KELVIN_MAX * ((1.0 - Y_REL_MIN) / (Y_REL_MAX - 1.0))

mentett = 0
for teljes_ut in csv_fajlok:
    fajlnev = os.path.basename(teljes_ut)
    mappanev = os.path.basename(os.path.dirname(teljes_ut))
    ra_fok, dec_fok = None, None
    json_ut = os.path.join(os.path.dirname(teljes_ut), "_info.json")
    if os.path.exists(json_ut):
        try:
            with open(json_ut, "r") as jf:
                js = json.load(jf)
                ra_fok = js.get("center_ra_deg") or js.get("galactic_l_deg")
                dec_fok = js.get("center_dec_deg") or js.get("galactic_b_deg")
        except:
            pass
    if ra_fok is None or dec_fok is None:
        m = re.search(r"ra(\d+)_dec([+-]\d+)", fajlnev + "_" + mappanev, re.IGNORECASE)
        if m:
            ra_fok, dec_fok = float(m.group(1)), float(m.group(2))

    if ra_fok is not None and dec_fok is not None:
        ra_ora = ra_fok / 15.0
        tiszta_nev = f"ra{int(ra_fok):03d}_dec{int(dec_fok):+04d}"
        try:
            df = pd.read_csv(teljes_ut, sep=",")
            df.columns = df.columns.str.strip()
            df = df.sort_values(by="frequency_hz")
            f_hz = df["frequency_hz"].values
            jel = df[melyik_oszlop].values
            if len(jel) != len(ref_jelszint):
                continue
            seb = 299792.458 * (1420405751.786 - f_hz) / 1420405751.786
            v_mask = (seb >= V_MIN_KMS) & (seb <= V_MAX_KMS)
            x_v, y_v = seb[v_mask], (jel / ref_jelszint)[v_mask]
            s_idx = np.argsort(x_v)
            x_v, y_v = x_v[s_idx], y_v[s_idx]

            if len(x_v) > 25:
                ablak = min(21, len(x_v) if len(x_v) % 2 == 1 else len(x_v) - 1)
                y_sm = np.clip(savgol_filter(y_v, window_length=ablak, polyorder=3), 0.97, None)
                fig, ax = plt.subplots(figsize=(10, 6), facecolor="#0c0d0d")
                ax.set_facecolor("#111314")
                szin = "#00ff66" if 285 <= ra_fok <= 305 else "#ff9900"
                cim_kieg = " [⭐ CYGNUS A RÁDIÓGALAXIS TARTOMÁNY]" if 285 <= ra_fok <= 305 else ""
                csucs = np.max(y_sm)
                
                l1, = ax.plot(x_v, y_sm, color=szin, linewidth=2.5, label=f"Mért profil: {tiszta_nev} [Max: {csucs:.4f}]")
                ax.set_ylim(Y_REL_MIN, Y_REL_MAX)
                ax.set_xlim(V_MIN_KMS, V_MAX_KMS)
                lb = ax.axhline(1.0, color="#777777", linewidth=0.8, label="Kalibrált Alapvonal (1.00)")
                ll = ax.axvline(0, color="#ff3333", linestyle=":", linewidth=1.5, label="Nyugvó hidrogén (LSR = 0 km/s)")
                vonalak = [l1, lb, ll]

                rv, rk = leker_ref(ra_fok, dec_fok)
                ref_info = "nincs ref"
                if rv is not None and len(rv) > 0:
                    km = float(np.nanmax(rk))
                    ref_info = f"HI4PI max: {km:.1f} K"
                    ax2 = ax.twinx()
                    lr, = ax2.plot(rv, rk, color="#00d4ff", linestyle="--", linewidth=1.8, alpha=0.85, label=f"HI4PI Referencia (2.4m / 6°) [Max: {km:.1f} K]")
                    ax2.set_ylim(Y_KELVIN_MIN, Y_KELVIN_MAX)
                    ax2.set_ylabel("Fényességi Hőmérséklet [K]", color="#00d4ff", fontsize=11)
                    ax2.tick_params(axis="y", colors="#00d4ff")
                    vonalak.append(lr)

                ax.set_xlabel("Radiális Sebesség [km/s]", color="#cccccc", fontsize=11)
                ax.set_ylabel("Relatív Intenzitás [I / I_baseline]", color="#cccccc", fontsize=11)
                ax.set_title(f"Rádióspektrum profil: {tiszta_nev}{cim_kieg}\nKoordináta: RA {ra_ora:.2f}h | DEC {dec_fok:+.1f}°", color="#ffffff", fontsize=12)
                ax.grid(True, color="#343434", linestyle="--", linewidth=0.5)
                ax.tick_params(colors="#cccccc")
                ax.legend(vonalak, [v.get_label() for v in vonalak], loc="upper right", facecolor="#111314", edgecolor="#343434", labelcolor="#cccccc")
                plt.tight_layout()
                plt.savefig(os.path.join(OUTPUT_KEP_DIR, f"{tiszta_nev}.png"), dpi=150, facecolor=fig.get_facecolor())
                plt.close(fig)
                mentett += 1
                print(f"✅ Elmentve: {tiszta_nev}.png | Mért max: {csucs:.4f} | {ref_info}")
        except Exception as e:
            print(f"❌ Hiba ({fajlnev}): {e}")

print(f"\n🎉 KÉSZ! {mentett} db összehasonlító spektrumkép elkészült.")
