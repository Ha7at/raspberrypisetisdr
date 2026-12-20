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
from astropy.io import fits
from astropy.wcs import WCS
from astropy.coordinates import SkyCoord
import astropy.units as u

# ================== BEÁLLÍTÁSOK ==================
ALAP_MAPPA = r"C:\seti\mapdata_radec"
BASELINE_UTVONAL = r"C:\seti\baseline.csv"
KIMENETI_MAPPA = r"C:\seti\mappa_spektrumok"
MELYIK_OSZLOP = "power_linear"
MAX_GORBE_PER_MAPPA = 35

# IDŐSZAK SZŰRÉSE (Formátum: "ÉÉÉÉ-HH-NN", pl. "2026-11-14", vagy None ha mindent kérsz)
KEZDO_DATUM = "2026-12-09"
ZARO_DATUM  = "2026-12-30"

REF_FITS_UTVONAL = r"C:\seti\lab_survey.fits"
SUGAR_FOK = 3.0

V_MIN_KMS = -145.0
V_MAX_KMS = 145.0
# =================================================

os.makedirs(KIMENETI_MAPPA, exist_ok=True)

kezdo_int = int(KEZDO_DATUM.replace("-", "")) if KEZDO_DATUM else None
zaro_int = int(ZARO_DATUM.replace("-", "")) if ZARO_DATUM else None
idoszak_cimke = f"{KEZDO_DATUM or 'eleje'} .. {ZARO_DATUM or 'vége'}" if (KEZDO_DATUM or ZARO_DATUM) else "Teljes időszak"
fajl_utotag = f"_{KEZDO_DATUM or 'start'}_{ZARO_DATUM or 'end'}" if (KEZDO_DATUM or ZARO_DATUM) else ""

print(f"📅 Kiválasztott időszak: {idoszak_cimke}")

ref_data, ref_wcs, ref_gal, ref_seb = None, None, None, False
if os.path.exists(REF_FITS_UTVONAL):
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

base_df = pd.read_csv(BASELINE_UTVONAL, sep=",")
base_df.columns = base_df.columns.str.strip()
base_jelszint = base_df.sort_values(by="frequency_hz")[MELYIK_OSZLOP].values

F0_HZ = 1420405751.786
C_KMS = 299792.458
cmap = plt.get_cmap("jet")

talalt_mappak = sorted([d for d in os.listdir(ALAP_MAPPA) if os.path.isdir(os.path.join(ALAP_MAPPA, d)) and "ra" in d.lower()])

for m_nev in talalt_mappak:
    teljes_mappa_ut = os.path.join(ALAP_MAPPA, m_nev)
    m_coord = re.search(r"ra(\d+)_dec([+-]\d+)", m_nev, re.IGNORECASE)
    ra_fok = float(m_coord.group(1)) if m_coord else None
    dec_fok = float(m_coord.group(2)) if m_coord else None

    csv_fajlok = []
    for f in os.listdir(teljes_mappa_ut):
        if f.endswith(".csv") and not f.startswith("_"):
            match_ido = re.search(r"(\d{8})_(\d{4,6})", f)
            if match_ido:
                d_str = match_ido.group(1)
                datum_int = int(d_str)
                
                # Dátumszűrés ellenőrzése
                if kezdo_int is not None and datum_int < kezdo_int:
                    continue
                if zaro_int is not None and datum_int > zaro_int:
                    continue
                    
                t_str = match_ido.group(2).ljust(6, "0")
                idobelyeg = int(d_str + t_str)
                datum_ido = f"{d_str[:4]}-{d_str[4:6]}-{d_str[6:8]} {t_str[:2]}:{t_str[2:4]}"
                csv_fajlok.append((idobelyeg, datum_ido, f))

    if not csv_fajlok:
        continue

    csv_fajlok.sort(key=lambda x: x[0])
    if len(csv_fajlok) > MAX_GORBE_PER_MAPPA:
        indices = np.linspace(0, len(csv_fajlok) - 1, MAX_GORBE_PER_MAPPA, dtype=int)
        kivalasztott = [csv_fajlok[i] for i in indices]
    else:
        kivalasztott = csv_fajlok

    fig, ax = plt.subplots(figsize=(14, 6.5), facecolor="#0c0d0d")
    ax.set_facecolor("#111314")

    darab = len(kivalasztott)
    mappa_max_y = 1.015
    vonalak = []

    for idx, (_, datum_ido, f_nev) in enumerate(kivalasztott):
        try:
            df = pd.read_csv(os.path.join(teljes_mappa_ut, f_nev), sep=",")
            df.columns = df.columns.str.strip()
            df = df.sort_values(by="frequency_hz")

            if "timestamp_utc" in df.columns and len(df) > 0:
                ts_raw = str(df["timestamp_utc"].iloc[0])
                if "T" in ts_raw:
                    datum_ido = ts_raw[:16].replace("T", " ")

            f_hz = df["frequency_hz"].values
            nyers_jel = df[MELYIK_OSZLOP].values
            if len(nyers_jel) != len(base_jelszint):
                continue

            kalibralt_jel = nyers_jel / base_jelszint
            seb = C_KMS * (F0_HZ - f_hz) / F0_HZ
            v_mask = (seb >= V_MIN_KMS) & (seb <= V_MAX_KMS)
            x_v, y_v = seb[v_mask], kalibralt_jel[v_mask]
            s_idx = np.argsort(x_v)
            x_v, y_v = x_v[s_idx], y_v[s_idx]

            if len(x_v) > 20:
                y_sm = np.clip(savgol_filter(y_v, window_length=15, polyorder=3), 0.98, None)
                akt_max = float(np.max(y_sm))
                if akt_max > mappa_max_y:
                    mappa_max_y = akt_max

                szin = cmap(idx / (darab - 1)) if darab > 1 else cmap(0.5)
                med_val = float(np.median(y_sm))
                cimke = f"#{idx+1:02d} | {datum_ido} ({med_val:.3f})"
                l, = ax.plot(x_v, y_sm, color=szin, linewidth=1.4, alpha=0.65, label=cimke)
                vonalak.append(l)
        except Exception:
            pass

    y0 = 0.992
    y1 = 1.0 + ((mappa_max_y - 1.0) * 1.22)
    ax.set_ylim(y0, y1)
    ax.set_xlim(V_MIN_KMS, V_MAX_KMS)

    lb = ax.axhline(1.0, color="#777777", linestyle="-", linewidth=0.9, label="Alapvonal (1.000)")
    ll = ax.axvline(0, color="#ff3333", linestyle=":", linewidth=1.3, label="Nyugvó HI (0 km/s)")
    vonalak.extend([lb, ll])

    if ra_fok is not None and dec_fok is not None:
        rv, rk = leker_ref(ra_fok, dec_fok)
        if rv is not None and len(rv) > 0:
            km = float(np.nanmax(rk))
            if km > 0.2:
                ax2 = ax.twinx()
                lr, = ax2.plot(rv, rk, color="#00d4ff", linestyle="--", linewidth=2.2, label=f"HI4PI Ref [Max: {km:.1f} K]")
                ax2.set_ylim(-km * 1.22 * ((1.0 - y0) / (y1 - 1.0)), km * 1.22)
                ax2.set_ylabel("HI4PI Fényességi Hőmérséklet [K]", color="#00d4ff", fontsize=10)
                ax2.tick_params(axis="y", colors="#00d4ff", labelsize=9)
                vonalak.append(lr)

    ax.set_xlabel("Radiális Sebesség [km/s]", color="#cccccc", fontsize=10)
    ax.set_ylabel("Relatív Intenzitás (Lineáris) [I / I_baseline]", color="#cccccc", fontsize=10)
    ax.set_title(f"Időben Rétegelt Spektrumvonalak + HI4PI – Koordináta: {m_nev}\n(Időszak: {idoszak_cimke} UTC)", color="#ffffff", fontsize=11, pad=12)
    ax.grid(True, color="#343434", linestyle="--", linewidth=0.5)
    ax.tick_params(colors="#cccccc", labelsize=9)

    oszlopok = 2 if len(vonalak) > 20 else 1
    ax.legend(
        vonalak, [v.get_label() for v in vonalak],
        bbox_to_anchor=(1.08, 1.0), loc="upper left",
        ncol=oszlopok, facecolor="#111314", edgecolor="#343434",
        labelcolor="#cccccc", fontsize=8
    )

    plt.tight_layout()
    fajl_kimenet = os.path.join(KIMENETI_MAPPA, f"spektrum_{m_nev}{fajl_utotag}.png")
    plt.savefig(fajl_kimenet, dpi=180, bbox_inches="tight", facecolor="#0c0d0d")
    plt.close(fig)
    print(f"✅ Kész: spektrum_{m_nev}{fajl_utotag}.png")

print("\n🎯 KÉSZ!")
