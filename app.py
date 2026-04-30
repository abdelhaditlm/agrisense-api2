"""
app.py — Backend Flask : Système d'Aide à la Décision Agricole
"""
from flask import Flask, request, jsonify, render_template
import os, sys

sys.path.insert(0, os.path.dirname(__file__))
from utils import load_bundle, predict_crop, compare_all_crops, get_recommendations, whatif_simulation

app = Flask(__name__)

BUNDLE_PATH = os.path.join(os.path.dirname(__file__), "outputs", "models", "decision_system_bundle.pkl")
bundle = load_bundle(BUNDLE_PATH)

CROPS       = list(bundle["strat_models_v4"].keys())
CROP_MEANS  = bundle["crop_means"]

# ── Routes ───────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html", crops=CROPS)

@app.route("/api/predict", methods=["POST"])
def api_predict():
    data = request.get_json()
    crop_name = data.get("crop_name")
    raw       = data.get("inputs", {})
    try:
        if crop_name:
            result = predict_crop(raw, crop_name, bundle)
        else:
            result = compare_all_crops(raw, bundle)
        return jsonify({"status": "ok", "data": result})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route("/api/recommend", methods=["POST"])
def api_recommend():
    data      = request.get_json()
    crop_name = data.get("crop_name")
    raw       = data.get("inputs", {})
    try:
        result = get_recommendations(raw, crop_name, bundle)
        return jsonify({"status": "ok", "data": result})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route("/api/whatif", methods=["POST"])
def api_whatif():
    data          = request.get_json()
    crop_name     = data.get("crop_name")
    raw           = data.get("inputs", {})
    modifications = data.get("modifications", {})
    try:
        result = whatif_simulation(raw, crop_name, bundle, modifications)
        return jsonify({"status": "ok", "data": result})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route("/api/crops", methods=["GET"])
def api_crops():
    return jsonify({"crops": CROPS, "crop_means": CROP_MEANS})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=7860, debug=False)
