/**
 * Groups of things Theia treats specially. Copied from
 * device/vision/vocabulary.py; the full list of names comes with the model
 * (public/models/theia-labels.json).
 */

// Part of the room, not objects: only mentioned in a hazard.
export const BACKGROUND = new Set(["wall", "window", "curtain", "rug", "doormat", "crosswalk"]);

// Things that move by themselves: only these get "coming towards you".
export const MOVERS = new Set([
  "person",
  "child",
  "dog",
  "cat",
  "cow",
  "car",
  "auto rickshaw",
  "bus",
  "truck",
  "motorcycle",
  "scooter",
  "bicycle",
  "van",
  "train",
]);

export const PEOPLE = new Set(["person", "child"]);

// Worth a warning when merely close ahead.
export const OBSTACLES = new Set([
  "door",
  "glass door",
  "stairs",
  "escalator",
  "wall",
  "pillar",
  "pole",
  "lamp post",
  "traffic cone",
  "barrier",
  "fence",
  "gate",
  "railing",
  "curb",
  "pothole",
  "puddle",
  "manhole",
  "step",
  "bench",
  "trash can",
  "dustbin",
  "fire hydrant",
  "tree",
  "rock",
  "cardboard box",
  "ladder",
  "construction barrier",
  "parked scooter",
  "shopping cart",
  "chair",
  "table",
  "desk",
  "stool",
  "bucket",
  "cable on floor",
  "car",
  "auto rickshaw",
  "bus",
  "truck",
  "motorcycle",
  "scooter",
  "bicycle",
  "van",
  "person",
  "child",
  "dog",
  "cow",
]);
