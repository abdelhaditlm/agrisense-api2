---
title: AgriSense
emoji: 🌾
colorFrom: green
colorTo: yellow
sdk: docker
pinned: false
---

# AgriSense — Système d'Aide à la Décision Agricole

Application de prédiction de rendement agricole par intelligence artificielle.

## Fonctionnalités
- Prédiction de rendement pour 6 cultures (LightGBM)
- Comparateur toutes cultures
- Recommandations SHAP (facteurs limitants)
- Simulateur What-If

## Stack
- Backend : Flask + LightGBM + SHAP
- Modèle embarqué (~4 Mo, offline)
- Déployé sur Hugging Face Spaces via Docker
