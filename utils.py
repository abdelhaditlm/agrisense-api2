"""
utils.py — Backend Flask : Système d'Aide à la Décision Agricole
================================================================
Chargement unique du bundle au démarrage de l'app Flask :

    from utils import load_bundle, predict_crop, compare_all_crops,
                      get_recommendations, whatif_simulation

    bundle = load_bundle("outputs/models/decision_system_bundle.pkl")
"""

import pickle
import numpy as np
import pandas as pd
import shap


# ════════════════════════════════════════════════════════════════════════════
# 1. CHARGEMENT DU BUNDLE
# ════════════════════════════════════════════════════════════════════════════

def load_bundle(bundle_path: str) -> dict:
    """Charge le bundle pickle une seule fois au démarrage Flask."""
    with open(bundle_path, "rb") as f:
        bundle = pickle.load(f)
    return bundle


# ════════════════════════════════════════════════════════════════════════════
# 2. CALCUL DES INDICES AGRONOMIQUES
#    Identique à add_engineered_features() du notebook (cell 9)
#    L'agriculteur entre les valeurs brutes → les indices sont calculés ici
# ════════════════════════════════════════════════════════════════════════════

def compute_engineered_features(raw: dict) -> dict:
    """
    Calcule les indices agronomiques à partir des mesures brutes.

    Paramètres
    ----------
    raw : dict avec les clés :
        N, P, K, Soil_pH, Soil_Moisture, Organic_Carbon,
        Temperature, Humidity, Rainfall, Sunlight_Hours,
        Wind_Speed, Fertilizer_Used, Pesticide_Used,
        Irrigation_Type (str : 'None'|'Drip'|'Sprinkler'|'Surface')

    Retour
    ------
    dict complet avec les indices calculés ajoutés
    """
    data = dict(raw)

    T  = data["Temperature"]
    H  = data["Humidity"]
    OPTIMAL_PH   = 6.5
    OPTIMAL_TEMP = 25.0

    # ── Groupe 1 : Sol & Nutriments ───────────────────────────────────────
    data["NBR"] = round(data["N"] / (data["P"] + data["K"] + 1), 4)
    data["SFI"] = round(
        (data["N"] + data["P"] + data["K"]) / (abs(data["Soil_pH"] - OPTIMAL_PH) + 1), 4
    )
    data["N_Efficiency"] = round(
        data["N"] * data["Soil_Moisture"] * (data["SFI"] / 100), 4
    )

    # ── Groupe 2 : Eau ────────────────────────────────────────────────────
    data["WAI"] = round(data["Rainfall"] * 0.6 + data["Soil_Moisture"] * 0.4, 4)
    es = 0.6108 * np.exp(17.27 * T / (T + 237.3))
    data["VPD"] = round(float(es * (1 - H / 100)), 4)

    # ── Groupe 3 : Climat ─────────────────────────────────────────────────
    temp_factor = max(0, 1 - abs(T - OPTIMAL_TEMP) / OPTIMAL_TEMP)
    data["PP"]  = round(data["Sunlight_Hours"] * temp_factor, 4)
    data["THI"] = round(
        (1.8 * T + 32) - (0.55 - 0.0055 * H) * (1.8 * T - 26), 4
    )

    # ── Groupe 4 : Stress ─────────────────────────────────────────────────
    humidity_stress = abs(H - 65) / 65
    ph_stress       = abs(data["Soil_pH"] - OPTIMAL_PH) / OPTIMAL_PH
    heat_stress     = max(0.0, (T - 35) / 35)
    data["CSS"]     = round((humidity_stress + ph_stress + heat_stress) / 3, 4)

    irrigation_map  = {"None": 1.0, "Sprinkler": 1.2, "Drip": 1.5, "Surface": 1.1}
    irr_weight      = irrigation_map.get(data.get("Irrigation_Type", "None"), 1.0)
    data["RI"]      = round(data["Rainfall"] * irr_weight, 4)

    return data


# ════════════════════════════════════════════════════════════════════════════
# 3. PRÉPARATION DU VECTEUR DE FEATURES
# ════════════════════════════════════════════════════════════════════════════

def _prepare_input(raw: dict, bundle: dict) -> tuple:
    """
    Transforme les entrées brutes en vecteur prêt pour le modèle.

    Retour : (X_raw_array, features_dict_complet)
    """
    # Calcul des indices
    data = compute_engineered_features(raw)

    # Encodage des variables catégorielles
    le_soil = bundle["label_encoders"]["Soil_Type"]
    le_irr  = bundle["label_encoders"]["Irrigation_Type"]
    le_crop = bundle["label_encoders"]["Crop_Type"]

    data["Soil_Type"]      = int(le_soil.transform([str(data["Soil_Type"])])[0])
    data["Irrigation_Type"] = int(le_irr.transform([str(data["Irrigation_Type"])])[0])

    # Construction du vecteur dans l'ordre exact de FEAT_STRAT
    feat_strat = bundle["FEAT_STRAT"]
    X = np.array([[data[f] for f in feat_strat]], dtype=np.float64)

    return X, data


# ════════════════════════════════════════════════════════════════════════════
# 4. PRÉDICTION POUR UNE CULTURE DONNÉE
# ════════════════════════════════════════════════════════════════════════════

def predict_crop(raw: dict, crop_name: str, bundle: dict) -> dict:
    """
    Prédit le rendement pour une culture donnée.

    Retour
    ------
    {
        "crop"         : str,
        "yield_index"  : float,
        "yield_ton_ha" : float,   # reconversion via crop_means
        "r2_model"     : float,   # fiabilité du modèle pour cette culture
    }
    """
    valid = list(bundle["strat_models_v4"].keys())
    if crop_name not in valid:
        raise ValueError(f"Culture '{crop_name}' inconnue. Disponibles : {valid}")

    X_raw, _ = _prepare_input(raw, bundle)

    sc    = bundle["strat_scalers_v4"][crop_name]
    model = bundle["strat_models_v4"][crop_name]
    info  = bundle["strat_results_v4"][crop_name]

    X_sc     = sc.transform(X_raw)
    y_pred_z = float(model.predict(X_sc)[0])

    # Dé-normalisation z-score (Sugarcane uniquement)
    if info["z_score_target"]:
        yield_index = y_pred_z * info["c_std"] + info["c_mean"]
    else:
        yield_index = y_pred_z

    # Reconversion en t/ha via crop_means du train
    crop_mean_yield = bundle["crop_means"].get(crop_name, 1.0)
    yield_ton_ha    = round(yield_index * crop_mean_yield, 2)

    return {
        "crop"        : crop_name,
        "yield_index" : round(float(yield_index), 4),
        "yield_ton_ha": yield_ton_ha,
        "r2_model"    : round(info["r2_te"], 4),
    }


# ════════════════════════════════════════════════════════════════════════════
# 5. COMPARATEUR — 6 CULTURES SIMULTANÉMENT
# ════════════════════════════════════════════════════════════════════════════

def compare_all_crops(raw: dict, bundle: dict) -> list:
    """
    Prédit le rendement pour les 6 cultures et retourne un classement.

    Retour
    ------
    Liste triée par yield_ton_ha décroissant :
    [
        {"rank": 1, "crop": "Maize", "yield_ton_ha": 9.2, "yield_index": 0.94, "r2_model": 0.66},
        ...
    ]
    """
    results = []
    for crop_name in bundle["strat_models_v4"].keys():
        try:
            pred = predict_crop(raw, crop_name, bundle)
            results.append(pred)
        except Exception as e:
            results.append({"crop": crop_name, "yield_ton_ha": None, "error": str(e)})

    # Tri décroissant par rendement prédit
    results_valid = [r for r in results if r.get("yield_ton_ha") is not None]
    results_valid.sort(key=lambda x: x["yield_ton_ha"], reverse=True)

    for i, r in enumerate(results_valid):
        r["rank"] = i + 1

    return results_valid


# ════════════════════════════════════════════════════════════════════════════
# 6. RECOMMANDATIONS SHAP
# ════════════════════════════════════════════════════════════════════════════

def get_recommendations(raw: dict, crop_name: str, bundle: dict,
                        top_n_negative: int = 3) -> dict:
    """
    Calcule les valeurs SHAP locales et génère des recommandations
    en langage compréhensible pour l'agriculteur.

    Retour
    ------
    {
        "yield_ton_ha"    : float,
        "yield_index"     : float,
        "mean_yield_ton_ha": float,       # rendement moyen de la culture
        "performance"     : str,          # "sous la moyenne" | "dans la moyenne" | "au-dessus"
        "top_penalties"   : [             # features qui pénalisent le plus
            {
                "feature"  : str,
                "label"    : str,
                "value"    : float,
                "shap"     : float,
                "status"   : str,         # "faible" | "élevé" | "ok"
                "message"  : str,         # message humain
            }, ...
        ],
        "top_strengths"   : [...],        # features qui aident le plus
    }
    """
    X_raw, data_full = _prepare_input(raw, bundle)

    sc    = bundle["strat_scalers_v4"][crop_name]
    model = bundle["strat_models_v4"][crop_name]
    info  = bundle["strat_results_v4"][crop_name]
    thresholds = bundle["FEATURE_THRESHOLDS"]
    feat_strat = bundle["FEAT_STRAT"]

    X_sc = sc.transform(X_raw)

    # ── Prédiction ────────────────────────────────────────────────────────
    y_pred_z = float(model.predict(X_sc)[0])
    if info["z_score_target"]:
        yield_index = y_pred_z * info["c_std"] + info["c_mean"]
    else:
        yield_index = y_pred_z

    crop_mean_yield  = bundle["crop_means"].get(crop_name, 1.0)
    yield_ton_ha     = round(yield_index * crop_mean_yield, 2)
    mean_yield_ton_ha = round(float(crop_mean_yield), 2)

    # Performance relative
    ratio = yield_index
    if ratio < 0.90:
        performance = "nettement sous la moyenne"
    elif ratio < 0.97:
        performance = "légèrement sous la moyenne"
    elif ratio <= 1.03:
        performance = "dans la moyenne"
    elif ratio <= 1.10:
        performance = "légèrement au-dessus de la moyenne"
    else:
        performance = "nettement au-dessus de la moyenne"

    # ── Calcul SHAP local ─────────────────────────────────────────────────
    try:
        explainer  = shap.TreeExplainer(model)
        shap_vals  = explainer.shap_values(X_sc)
        if isinstance(shap_vals, list):
            shap_vals = shap_vals[0]
        shap_arr = np.array(shap_vals).flatten()
    except Exception:
        # Fallback sans SHAP — retour prédiction seule sans messages détaillés
        return {
            "yield_ton_ha"     : yield_ton_ha,
            "yield_index"      : round(float(yield_index), 4),
            "mean_yield_ton_ha": mean_yield_ton_ha,
            "performance"      : performance,
            "top_penalties"    : [],
            "top_strengths"    : [],
            "shap_available"   : False,
        }

    # ── Construction des résultats par feature ────────────────────────────
    feature_items = []
    for i, feat in enumerate(feat_strat):
        val       = float(data_full.get(feat, X_raw[0, i]))
        shap_val  = float(shap_arr[i])
        thresh    = thresholds.get(feat)

        if thresh is None:
            continue

        # Statut selon seuils
        if val < thresh["low"]:
            status  = "faible"
            message = thresh["msg_low"].format(val=val)
        elif val > thresh["high"]:
            status  = "élevé"
            message = thresh["msg_high"].format(val=val)
        else:
            status  = "ok"
            message = thresh["msg_ok"].format(val=val)

        feature_items.append({
            "feature": feat,
            "label"  : thresh["label"],
            "value"  : round(val, 3),
            "unit"   : thresh["unit"],
            "shap"   : round(shap_val, 5),
            "status" : status,
            "message": message,
        })

    # Tri : pénalités = SHAP les plus négatifs | forces = SHAP les plus positifs
    feature_items.sort(key=lambda x: x["shap"])
    top_penalties = feature_items[:top_n_negative]
    top_strengths = list(reversed(feature_items[-top_n_negative:]))

    return {
        "crop"             : crop_name,
        "yield_ton_ha"     : yield_ton_ha,
        "yield_index"      : round(float(yield_index), 4),
        "mean_yield_ton_ha": mean_yield_ton_ha,
        "performance"      : performance,
        "top_penalties"    : top_penalties,
        "top_strengths"    : top_strengths,
        "shap_available"   : True,
    }


# ════════════════════════════════════════════════════════════════════════════
# 7. SIMULATEUR WHAT-IF
# ════════════════════════════════════════════════════════════════════════════

def whatif_simulation(raw: dict, crop_name: str, bundle: dict,
                      modifications: dict) -> dict:
    """
    Simule l'impact d'une modification de paramètres sur le rendement.

    Paramètres
    ----------
    raw           : dict des mesures actuelles de la parcelle
    crop_name     : culture ciblée
    modifications : dict des paramètres à modifier, ex. {"N": 60, "Rainfall": 500}

    Retour
    ------
    {
        "crop"           : str,
        "baseline"       : {"yield_ton_ha": float, "yield_index": float},
        "simulated"      : {"yield_ton_ha": float, "yield_index": float},
        "delta_ton_ha"   : float,   # gain estimé
        "delta_pct"      : float,   # gain en %
        "modifications"  : dict,    # ce qui a été modifié
        "interpretation" : str,     # message humain sur le résultat
    }
    """
    # Prédiction baseline
    baseline = predict_crop(raw, crop_name, bundle)

    # Application des modifications
    raw_modified = dict(raw)
    raw_modified.update(modifications)

    # Prédiction simulée
    simulated = predict_crop(raw_modified, crop_name, bundle)

    delta_ton_ha = round(simulated["yield_ton_ha"] - baseline["yield_ton_ha"], 2)
    delta_pct    = round(
        100 * delta_ton_ha / baseline["yield_ton_ha"]
        if baseline["yield_ton_ha"] > 0 else 0, 1
    )

    # Message d'interprétation
    mods_str = ", ".join([f"{k} → {v}" for k, v in modifications.items()])
    if delta_ton_ha > 0.5:
        interpretation = (
            f"En appliquant les modifications ({mods_str}), "
            f"le rendement estimé de {crop_name} passerait de "
            f"{baseline['yield_ton_ha']} à {simulated['yield_ton_ha']} t/ha "
            f"(+{delta_ton_ha} t/ha, soit +{delta_pct}%). "
            f"Ces ajustements sont rentables et recommandés."
        )
    elif delta_ton_ha > 0:
        interpretation = (
            f"Les modifications ({mods_str}) apportent une légère amélioration "
            f"(+{delta_ton_ha} t/ha, +{delta_pct}%) sur {crop_name}. "
            f"L'impact reste modéré — combinez avec d'autres leviers."
        )
    elif delta_ton_ha == 0:
        interpretation = (
            f"Les modifications ({mods_str}) n'ont pas d'impact significatif "
            f"sur le rendement estimé de {crop_name}."
        )
    else:
        interpretation = (
            f"Attention : les modifications ({mods_str}) réduiraient le rendement "
            f"de {abs(delta_ton_ha)} t/ha ({delta_pct}%). "
            f"Ces paramètres semblent déjà à leur niveau optimal."
        )

    return {
        "crop"          : crop_name,
        "baseline"      : {
            "yield_ton_ha": baseline["yield_ton_ha"],
            "yield_index" : baseline["yield_index"],
        },
        "simulated"     : {
            "yield_ton_ha": simulated["yield_ton_ha"],
            "yield_index" : simulated["yield_index"],
        },
        "delta_ton_ha"  : delta_ton_ha,
        "delta_pct"     : delta_pct,
        "modifications" : modifications,
        "interpretation": interpretation,
    }
