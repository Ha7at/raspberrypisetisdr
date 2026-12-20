#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import numpy as np
import pandas as pd

# ================== BEÁLLÍTÁSOK ==================
FORRAS_MAPPA = r"C:\seti\baseline"       # Ide másold be a szűrt, 10^7-es délutáni fájlokat!
KIMENETI_FAJL = r"C:\seti\baseline.csv"   # A végleges, tiszta új Baseline helye
MELYIK_OSZLOP = "power_linear"           # A lineáris teljesítmény oszlopnév
# =================================================

if not os.path.exists(FORRAS_MAPPA):
    os.makedirs(FORRAS_MAPPA)
    print(f"🟩 Létrehoztam a mappát: {FORRAS_MAPPA}")
    print("👉 Kérlek, másolj bele néhány délutáni, szűrt CSV fájlt, majd indítsd el újra a programot!")
    exit(0)

csv_fajlok = sorted([f for f in os.listdir(FORRAS_MAPPA) if f.endswith(".csv")])

if not csv_fajlok:
    print(f"⚠️ A {FORRAS_MAPPA} mappa üres! Másolj bele kora délutáni szűrt fájlokat.")
    exit(0)

print(f"📡 Új Mester Alapvonal generálása {len(csv_fajlok)} db fájl átlagolásával...")

frekvenciak_hz = None
osszes_linearis_energia = None
valid_files_count = 0

for f_nev in csv_fajlok:
    try:
        teljes_ut = os.path.join(FORRAS_MAPPA, f_nev)
        df = pd.read_csv(teljes_ut, sep=",")
        df.columns = df.columns.str.strip()
        
        if MELYIK_OSZLOP not in df.columns or "frequency_hz" not in df.columns:
            print(f"  ⚠️ Kihagyva: {f_nev} - hiányzó oszlop!")
            continue
            
        # Rendezés frekvencia szerint a biztos illeszkedésért
        df = df.sort_values(by="frequency_hz")
        p_linear = df[MELYIK_OSZLOP].values
        
        if osszes_linearis_energia is None:
            frekvenciak_hz = df["frequency_hz"].values
            osszes_linearis_energia = p_linear.astype(np.float64).copy()
        else:
            # Védelem eltérő sorhosszúságú fájlok ellen
            if len(p_linear) != len(osszes_linearis_energia):
                print(f"  ⚠️ Kihagyva: {f_nev} - eltérő pontszám ({len(p_linear)} db a várt {len(osszes_linearis_energia)} helyett)!")
                continue
            osszes_linearis_energia += p_linear
            
        valid_files_count += 1
        print(f"  ✓ Beolvasva: {f_nev}")
        
    except Exception as e:
        print(f"  ❌ Hiba a(z) {f_nev} fájlnál: {e}")

if valid_files_count == 0:
    print("❌ Egyetlen fájlt sem sikerült érvényesen beolvasni!")
    exit(1)

# Átlagolás
atlag_linearis = osszes_linearis_energia / valid_files_count

# Új Baseline DataFrame összeállítása
uj_base_df = pd.DataFrame({
    "frequency_hz": frekvenciak_hz.astype(int),
    MELYIK_OSZLOP: atlag_linearis
})

# Mentés FIX 4 tizedesjeggyel, hogy megmaradjon a finom dinamika!
uj_base_df.to_csv(KIMENETI_FAJL, index=False, sep=",", float_format="%.4f")

print("\n" + "⭐"*25)
print("✅ SIKER! Az új, 4 tizedesjegy pontosságú Mester Alapvonal elkészült!")
print(f"📊 Átlagolt fájlok száma: {valid_files_count} db ({len(frekvenciak_hz)} frekvenciapont)")
print(f"💾 Elmentve ide: {KIMENETI_FAJL}")
print("⭐"*25)
