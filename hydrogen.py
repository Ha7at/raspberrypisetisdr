#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import pandas as pd

# ================= CONFIG =================
INPUT_FOLDER = r"C:\seti\usbdata"
OUTPUT_FOLDER = r"C:\seti\hydrogen"

# Hidrogénvonal és a letörésmentes ablak (Hz) -> 1420.4058 +/- 0.700 MHz
HI_FREQ_HZ = 1420.4058e6
ABLAK_SUGAR_HZ = 0.700e6

FREQ_MIN = HI_FREQ_HZ - ABLAK_SUGAR_HZ  # 1419.7058 MHz
FREQ_MAX = HI_FREQ_HZ + ABLAK_SUGAR_HZ  # 1421.1058 MHz

# FIX skálázási szorzó (minden fájlra azonos 10^7 szorzó)
FIX_SCALE_FACTOR = 1e7

CHUNK_SIZE = 100_000 
# ==========================================

print("📡 CSV Jelátalakító (Letörésmentes ±0.700 MHz sáv + FIX 10^7 skála)")
print(f"Szűrt tartomány: {FREQ_MIN/1e6:.4f} - {FREQ_MAX/1e6:.4f} MHz\n")

if not os.path.exists(INPUT_FOLDER):
    print(f"❌ A bemeneti mappa nem létezik: {INPUT_FOLDER}")
    exit(1)

os.makedirs(OUTPUT_FOLDER, exist_ok=True)
csv_files = sorted([f for f in os.listdir(INPUT_FOLDER) if f.endswith(".csv")])

if not csv_files:
    print("❌ Nincs CSV fájl a megadott mappában!")
    exit(1)

processed = 0

for file_idx, file in enumerate(csv_files, 1):
    input_path = os.path.join(INPUT_FOLDER, file)
    output_path = os.path.join(OUTPUT_FOLDER, file)
    
    print(f"[{file_idx}/{len(csv_files)}] ⏳ {file} feldolgozása...", end="\r")
    
    try:
        header = pd.read_csv(input_path, nrows=0)
        if "frequency_hz" not in header.columns:
            print(f"⚠️  {file} - hiányzik a 'frequency_hz' oszlop! Kihagyva.            ")
            continue
            
        db_col = next((col for col in ["power_db_smoothed", "power_db"] if col in header.columns), None)
        if not db_col:
            print(f"⚠️  {file} - hiányzik a dB oszlop! Kihagyva.                          ")
            continue
                
        first_chunk = True
        total_rows_saved = 0
        
        for chunk in pd.read_csv(input_path, chunksize=CHUNK_SIZE):
            # 1. Szűrés a letörésmentes ±0.700 MHz-es tartományra
            df_filtered = chunk[
                (chunk["frequency_hz"] >= FREQ_MIN) & 
                (chunk["frequency_hz"] <= FREQ_MAX)
            ].copy()
            
            if not df_filtered.empty:
                # 2. Átváltás lineáris teljesítménnyé (FIX 10^7-es szorzóval)
                df_filtered["power_linear"] = (10 ** (df_filtered[db_col] / 10.0)) * FIX_SCALE_FACTOR
                
                # Régi dB oszlop eldobása, a timestamp_utc és frequency_hz megmarad
                df_filtered = df_filtered.drop(columns=[db_col])
                
                # 3. Mentés fix 4 tizedesjegy formátummal
                df_filtered.to_csv(
                    output_path, 
                    index=False, 
                    mode='w' if first_chunk else 'a', 
                    header=first_chunk,
                    float_format="%.4f"
                )
                first_chunk = False
                total_rows_saved += len(df_filtered)
        
        if total_rows_saved > 0:
            print(f"✅ {file} → {total_rows_saved} tiszta pont elmentve (fix 4 tizedesjeggyel).")
            processed += 1
        else:
            print(f"⚠️  {file} - nincs adat a tartományban.                      ")
            if os.path.exists(output_path):
                os.remove(output_path)
                
    except Exception as e:
        print(f"\n❌ {file} - hiba történt: {e}")

print("\n" + "="*60)
print(f"Kész! Sikeresen feldolgozott fájlok: {processed}/{len(csv_files)}")
print(f"Mentési hely: {OUTPUT_FOLDER}")
