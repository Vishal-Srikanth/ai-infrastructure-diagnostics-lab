from pathlib import Path
import joblib
import numpy as np

MODEL_PATH=Path(__file__).resolve().parent/"model.joblib"


class HealthModel:

    def __init__(self):
        self.model=None
        self.features=[]
        self.version=None

    def load(self):
        artifact=joblib.load(MODEL_PATH)

        self.model=artifact["model"]
        self.features=artifact["features"]
        self.version=artifact["version"]

    def is_ready(self):
        return self.model is not None

    def predict(self,telemetry):
        if not self.is_ready():
            raise RuntimeError("Model is not loaded")

        #preserve training feature order
        X=np.array([
            [telemetry[feature] for feature in self.features]
        ])

        prediction=self.model.predict(X)[0]
        probabilities=self.model.predict_proba(X)[0]

        return {
            "prediction":str(prediction),
            "confidence":float(np.max(probabilities)),
            "model_version":self.version
        }