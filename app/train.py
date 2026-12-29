from pathlib import Path
import numpy as np
import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score,classification_report

SEED=42
FEATURES=["cpu","memory","disk","latency","error_rate"]
MODEL_PATH=Path(__file__).resolve().parent/"model.joblib"


def generate_data(n=5000):
    rng=np.random.default_rng(SEED)

    #generate a larger candidate dataset
    X=rng.uniform(
        low=[0,0,0,5,0],
        high=[100,100,100,1000,15],
        size=(n*30,5)
    )

    #assign synthetic health labels
    degraded=np.any(X>=[75,80,80,250,3],axis=1)
    critical=np.any(X>=[95,95,95,750,10],axis=1)

    y=np.where(critical,"critical",
               np.where(degraded,"degraded","healthy"))

    #sample approximately equal numbers from each class
    indices=[]

    for i,label in enumerate(["healthy","degraded","critical"]):
        candidates=np.flatnonzero(y==label)
        count=n//3+(i<n%3)
        selected=rng.choice(candidates,size=count,replace=False)
        indices.extend(selected)

    #shuffle the balanced dataset
    indices=rng.permutation(indices)

    return X[indices],y[indices]


def train():
    X,y=generate_data()

    X_train,X_test,y_train,y_test=train_test_split(
        X,y,test_size=0.2,random_state=SEED,stratify=y
    )

    model=RandomForestClassifier(
        n_estimators=50,max_depth=6,
        random_state=SEED,n_jobs=1
    )

    model.fit(X_train,y_train)
    predictions=model.predict(X_test)

    print("Training samples:",len(X_train))
    print("Testing samples:",len(X_test))

    labels,counts=np.unique(y,return_counts=True)
    print("Class distribution:",dict(zip(labels,counts)))

    print(f"Accuracy: {accuracy_score(y_test,predictions):.4f}")
    print(classification_report(y_test,predictions,zero_division=0))

    #serialize model and metadata
    artifact={
        "model":model,
        "features":FEATURES,
        "version":"1.0.0"
    }

    joblib.dump(artifact,MODEL_PATH)

    print("Model saved:",MODEL_PATH)
    print(f"Artifact size: {MODEL_PATH.stat().st_size/1024:.2f} KiB")


if __name__=="__main__":
    train()