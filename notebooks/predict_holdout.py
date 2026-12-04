import os
import sys

for sub in ("tracks", "src", "src/bsp"):
    sys.path.insert(0, os.path.abspath(os.path.join("..", sub)))

from sleep_edf import SleepEDFTrack, HOLDOUT_SUBJECTS
from sleep_config import CURRENT_CFG
from sleep_crop import lights_off_epochs, crop_lights_off
from sleep_submission import write_full_night_submission

TRAIN_DIR = os.path.join("data_cache", "sleep_edf")
HOLDOUT_DIR = os.path.join("..", "data", "holdout")          # separate from the training data
OUT = os.path.join("..", "predictions.csv")
SUBSET = [i for i in range(11) if i not in HOLDOUT_SUBJECTS] + [20, 30, 41, 33, 43, 50, 60, 70, 61, 71]
SUBJECTS = [f"SC4{i:02d}" for i in SUBSET]

if os.path.exists(OUT):
    sys.exit(f"{OUT} already exists: the hold-out is predicted only once")

track = SleepEDFTrack(cfg=CURRENT_CFG)

# final model: all 20 training subjects, lights-off windows, no cross-validation
full_train = [r for r in track.load(TRAIN_DIR) if r.group in SUBJECTS]
off_train = lights_off_epochs(full_train, TRAIN_DIR)
model = track.train_baseline([crop_lights_off(r, off_train) for r in full_train])

# hold-out: only the course's hold-out ids, in their own folder
track.download_holdout(HOLDOUT_DIR)
holdout = track.load(HOLDOUT_DIR)
off_hold = lights_off_epochs(holdout, HOLDOUT_DIR)
write_full_night_submission(track, holdout, off_hold, OUT, model)
print("wrote", OUT)
