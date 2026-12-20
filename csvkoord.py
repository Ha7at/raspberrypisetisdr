#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import shutil
import re
import math
from datetime import datetime, timezone
from astropy.time import Time
from astropy.coordinates import EarthLocation, AltAz, SkyCoord
import astropy.units as u

# ================== BEÁLLÍTÁSOK ==================
SOURCE_FOLDER = r"C:\seti\hydrogen"          # Nyers mérési fájlok helye
DEST_FOLDER = r"C:\seti\mapdata_radec"       # Célmappa (futtatás előtt érdemes kiüríteni!)

# ANTENNA VALÓS FIZIKAI IRÁNYA ERDŐKERTESEN (Zenit = függőlegesen felfelé)
ANT_AZ = 180.0     # Dél felé tájolva
ANT_EL = 90.0      # Valós 90.0 fokos zenit állás

# MEGFIGYELŐHELY (Erdőkertes, HU)
LAT = 47.523
LON = 19.325
ELEV_M = 150

COORD_STEP = 4    # 4 fokos finomított rács (16 percnyi égbolt-átvonulás / mappa)
NAPPALI_SZURO = False  # False = minden fájl feldolgozása; True = 10:00-16:00 UTC kihagyása
# =================================================

os.makedirs(DEST_FOLDER, exist_ok=True)

print("🔧 csvkoord.py - VALÓS ZENIT IRÁNYÚ, 2 FOKOS ASTROPY KOORDINÁTA RENDEZŐ\n")

# Erdőkertes elhelyezkedése
loc = EarthLocation(lat=LAT*u.deg, lon=LON*u.deg, height=ELEV_M*u.m)

def csv_filename_to_timestamp(filename):
    try:
        base = filename.replace(".csv", "")
        match_ido = re.search(r"(\d{8})_(\d{4})", base)
        if match_ido:
            date_part = match_ido.group(1)
            time_part = match_ido.group(2)
            return datetime(
                int(date_part[:4]), int(date_part[4:6]), int(date_part[6:8]), 
                int(time_part[:2]), int(time_part[2:4]), 0, tzinfo=timezone.utc
            )
    except Exception:
        return None

def get_radec_coords(dt):
    try:
        t = Time(dt, scale='utc', location=loc)
        altaz_frame = AltAz(obstime=t, location=loc)
        altaz_coord = SkyCoord(alt=ANT_EL*u.deg, az=ANT_AZ*u.deg, frame=altaz_frame)
        radec_coord = altaz_coord.transform_to('icrs')
        
        ra_deg = float(radec_coord.ra.degree)
        dec_deg = float(radec_coord.dec.degree)
        return ra_deg, dec_deg
    except Exception:
        return None, None

def get_folder_name(ra, dec):
    # Szigorú lefelé kerekítés 2 fokos dobozokba
    ra_bin = int(math.floor(ra / COORD_STEP) * COORD_STEP)
    dec_bin = int(math.floor(dec / COORD_STEP) * COORD_STEP)
    return f"ra{ra_bin:03d}_dec{dec_bin:+04d}"

# ================ CSV FELDOLGOZÁSA ================
csv_files = sorted([f for f in os.listdir(SOURCE_FOLDER) if f.endswith(".csv")])
print(f"📡 {len(csv_files)} db fájl átvilágítása a valós égi koordináták szerint (2°-os rács)...")

copied_count, skipped_count = 0, 0

for file in csv_files:
    if file.startswith("ra"):
        continue 
    
    dt_utc = csv_filename_to_timestamp(file)
    if dt_utc is None:
        continue
    
    # Opcionális nappali szűrő
    if NAPPALI_SZURO and (10 <= dt_utc.hour < 16):
        continue
    
    ra_gal, dec_gal = get_radec_coords(dt_utc)
    if ra_gal is None:
        continue
    
    folder_name = get_folder_name(ra_gal, dec_gal)
    dest_path = os.path.join(DEST_FOLDER, folder_name)
    os.makedirs(dest_path, exist_ok=True)
    
    dst_file = os.path.join(dest_path, file)
    
    if os.path.exists(dst_file):
        skipped_count += 1
    else:
        try:
            shutil.copy2(os.path.join(SOURCE_FOLDER, file), dst_file)
            print(f"✅ {file} ➡️ {folder_name}/ (Valós RA={ra_gal:.1f}°, DEC={dec_gal:+.1f}°)")
            copied_count += 1
        except Exception as e:
            print(f"⚠️ Másolási hiba ({file}): {e}")

print("\n" + "="*70)
print("✅ A 2 FOKOS, VALÓS ZENIT KOORDINÁTA-RENDEZÉS SIKERESEN LEFUTOTT")
print(f"Mappákba másolva: {copied_count} db | Átugorva/Meglévő: {skipped_count} db")
print("="*70)
