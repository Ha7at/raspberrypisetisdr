#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import SoapySDR
from SoapySDR import *
import numpy as np
import time
import csv
from datetime import datetime, timezone
import os

# ================== CONFIG ==================
CENTER_FREQ = 1420.4058e6      # Pontosan a Hidrogénvonalon (Low-IF tolja el a DC-t!)
SAMPLE_RATE = 2e6              # 2 MHz sávszélesség (1419.4 - 1421.4 MHz ablak)
RFGR = 0                       # Kisebb RF erősítés az LNA mögé (0=max, 9=min)
IFGR = 35                      # Biztonságos IF csillapítás (20-59 dB)
FFT_SIZE = 2048                # ~976 Hz-es csatornafelbontás (nagyon részletes!)

# ÚJRASZÁMOLVA 2 MHz-re: 234375 blokk * 2048 minta = 480 millió minta = PONTOSAN 4.00 PERC!
INTEGRATIONS = 234375       
BUFFER_SIZE = 65536            
OUTPUT_DIR = "/mnt/hydrogen_usb/hydrogen"

USE_LOW_IF = True              # LOW-IF BEKAPCSOLVA (A DC tüske 1.536/1.62 MHz-re ugrik, kívül a 2 MHz-es sávon!)
USE_HAMMING = True
ENABLE_IQ_CORR = False          
# ============================================

os.makedirs(OUTPUT_DIR, exist_ok=True)

print("="*60, flush=True)
print("📡 2 MHz LOW-IF HI OBSERVER (RSP1A - 4 PERCES ÜTEM)", flush=True)
print("="*60, flush=True)
print(f"Középfrekvencia: {CENTER_FREQ/1e6:.4f} MHz", flush=True)
print(f"Mintavételi sáv: {SAMPLE_RATE/1e6:.1f} MHz (1419.4 - 1421.4 MHz)", flush=True)
print(f"Frekvencia felbontás: {SAMPLE_RATE/FFT_SIZE:.1f} Hz / pont", flush=True)
print(f"Várt mérések száma: {INTEGRATIONS} blokk (Pontosan 4.00 perc)", flush=True)
print("="*60, flush=True)

# ========= SDR INITIALIZATION =========
sdr = SoapySDR.Device(dict(driver="sdrplay"))
sdr.setSampleRate(SOAPY_SDR_RX, 0, SAMPLE_RATE)
sdr.setFrequency(SOAPY_SDR_RX, 0, CENTER_FREQ)

sdr.setGainMode(SOAPY_SDR_RX, 0, False)
sdr.setGain(SOAPY_SDR_RX, 0, "RFGR", RFGR)
sdr.setGain(SOAPY_SDR_RX, 0, "IFGR", IFGR)

# Low-IF (1.536 MHz / 1.62 MHz) beállítása
try:
    if USE_LOW_IF:
        sdr.writeSetting("if_type", "1")
        sdr.writeSetting("if_freq", "1536000")   # � IDE KELL BE�RNI! (1.62 MHz Hz-ben megadva)
        print("Mód: LOW-IF (DC offset eltolva a sávon kívülre!)", flush=True)
    else:
        sdr.writeSetting("if_type", "0")
        print("Mód: ZERO-IF", flush=True)
except Exception as e:
    print("IF beállítási hiba:", e, flush=True)

try:
    sdr.writeSetting("dc_offset_mode", "true")
    print("Hardveres DC korrekció: BE", flush=True)
except:
    pass

try:
    if ENABLE_IQ_CORR:
        sdr.writeSetting("iqcorr_ctrl", "true")
        print("Hardveres IQ korrekció: BE", flush=True)
    else:
        sdr.writeSetting("iqcorr_ctrl", "false")
        print("Hardveres IQ korrekció: KI", flush=True)
except:
    pass

rxStream = sdr.setupStream(SOAPY_SDR_RX, SOAPY_SDR_CF32,)
sdr.activateStream(rxStream)

window = np.hamming(FFT_SIZE) if USE_HAMMING else np.ones(FFT_SIZE)
freqs = np.fft.fftshift(np.fft.fftfreq(FFT_SIZE, d=1/SAMPLE_RATE)) + CENTER_FREQ 

print("\nMérés elindult...\n", flush=True)

# ================= MAIN LOOP =================
try:
    while True:
        timestamp = datetime.now(timezone.utc)
        filename = os.path.join(OUTPUT_DIR, timestamp.strftime("%Y%m%d_%H%M.csv"))

        print(f"💾 Rögzítés: {os.path.basename(filename)}", flush=True)

        spectrum_accum = np.zeros(FFT_SIZE)
        valid_blocks = 0

        while valid_blocks < INTEGRATIONS:
            buff = np.empty(BUFFER_SIZE, np.complex64)
            sr = sdr.readStream(rxStream, [buff], BUFFER_SIZE, timeoutUs=500000)

            if sr.ret > 0:
                valid_samples = buff[:sr.ret]
                
                if len(valid_samples) >= FFT_SIZE:
                    num_chunks = len(valid_samples) // FFT_SIZE
                    
                    for j in range(num_chunks):
                        if valid_blocks >= INTEGRATIONS:
                            break
                        chunk = valid_samples[j*FFT_SIZE:(j+1)*FFT_SIZE]
                        windowed = chunk * window
                        fft_result = np.fft.fftshift(np.fft.fft(windowed))
                        
                        power_linear = (np.abs(fft_result)**2) / FFT_SIZE
                        spectrum_accum += power_linear
                        valid_blocks += 1
            else:
                time.sleep(0.001)

        spectrum_avg = spectrum_accum / valid_blocks
        spectrum_db = 10 * np.log10(spectrum_avg + 1e-12)

        with open(filename, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp_utc", "frequency_hz", "power_db_smoothed"])
            for f_hz, p_db in zip(freqs, spectrum_db):
                writer.writerow([timestamp.isoformat(), int(f_hz), round(p_db, 4)])

        # Élő statisztika
        hi_zona_idx = (freqs >= 1420.25e6) & (freqs <= 1420.55e6)
        peak_idx_hi = np.argmax(spectrum_db[hi_zona_idx])
        peak_freq = freqs[hi_zona_idx][peak_idx_hi]
        peak_val = spectrum_db[hi_zona_idx][peak_idx_hi]
        mean_val = np.mean(spectrum_db)
        snr = peak_val - mean_val

        print(f"  -> Elmentve. HI Csúcs: {peak_freq/1e6:.4f} MHz | SNR: {snr:.2f} dB\n", flush=True)

except KeyboardInterrupt:
    print("\n⏹ Megfigyelés leállítva.", flush=True)

sdr.deactivateStream(rxStream)
sdr.closeStream(rxStream)
print("Done.", flush=True)
