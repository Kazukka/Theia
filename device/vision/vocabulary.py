"""
vocabulary.py - The things Theia looks for.

YOLOE is an "open-vocabulary" detector: instead of a fixed list baked into the
model, we give it the names of the things we care about and it finds them.
This list is chosen for someone moving around indoors and outdoors: obstacles
and landmarks first (doors, stairs, poles), then everyday objects.

Names are written the way Theia should say them. Keep them short and common.
"""

VOCABULARY = [
    # People and animals
    "person", "child", "dog", "cat", "cow", "bird",
    # Getting around: obstacles, landmarks, things to walk into or trip over
    "door", "doorway", "open door", "stairs", "escalator", "elevator", "ramp",
    "wall", "pillar", "pole", "lamp post", "traffic light", "traffic cone",
    "barrier", "fence", "gate", "railing", "handrail", "curb", "pothole",
    "puddle", "manhole", "speed bump", "crosswalk", "bench", "trash can",
    "fire hydrant", "mailbox", "signboard", "stop sign", "street sign",
    "tree", "bush", "potted plant", "rock", "cardboard box", "ladder",
    "construction barrier", "parked scooter", "shopping cart", "wheelchair",
    "stroller", "umbrella", "window", "glass door", "mirror", "rug",
    "doormat", "cable on floor", "step",
    # Vehicles
    "car", "auto rickshaw", "bus", "truck", "motorcycle", "scooter", "bicycle",
    "van", "train",
    # Furniture and home
    "chair", "sofa", "bed", "table", "desk", "shelf", "cupboard", "wardrobe",
    "drawer", "stool", "cushion", "pillow", "curtain", "fan", "ceiling fan",
    "air conditioner", "lamp", "light switch", "power socket", "clock",
    "television", "refrigerator", "microwave", "oven", "stove", "sink",
    "washing machine", "toilet", "bathtub", "shower", "towel", "bucket",
    "dustbin", "broom", "mop", "iron", "kettle", "pressure cooker",
    # Food and kitchen
    "cup", "mug", "glass", "bottle", "water bottle", "plate", "bowl", "spoon",
    "fork", "knife", "pan", "pot", "tray", "food", "fruit", "banana", "apple",
    "orange", "bread", "jar",
    # Personal items
    "phone", "laptop", "keyboard", "computer mouse", "monitor", "remote control",
    "charger", "headphones", "earphones", "book", "notebook", "pen", "paper",
    "bag", "backpack", "handbag", "suitcase", "wallet", "keys", "glasses",
    "sunglasses", "watch", "medicine", "pill bottle", "toothbrush", "comb",
    "shoe", "slipper", "jacket", "cap", "helmet",
    # Money and shops
    "banknote", "coin", "card", "counter", "cash register", "shopping bag",
]

# Things that are part of the room, not objects. Theia only mentions them in
# a hazard (e.g. a wall close ahead), never in "I can see..." descriptions.
BACKGROUND = {"wall", "window", "curtain", "rug", "doormat", "crosswalk"}

# Things that move by themselves. Only these get "coming towards you"
# warnings; a chair can't approach, the user walks towards it instead.
MOVERS = {
    "person", "child", "dog", "cat", "cow", "car", "auto rickshaw", "bus",
    "truck", "motorcycle", "scooter", "bicycle", "van", "train",
}

# People get a clothing description when they are announced.
PEOPLE = {"person", "child"}

# Things worth warning about even when they are only close (not approaching),
# because walking into or onto them can hurt.
OBSTACLES = {
    "door", "glass door", "stairs", "escalator", "wall", "pillar", "pole",
    "lamp post", "traffic cone", "barrier", "fence", "gate", "railing", "curb",
    "pothole", "puddle", "manhole", "step", "bench", "trash can", "dustbin",
    "fire hydrant", "tree", "rock", "cardboard box", "ladder",
    "construction barrier", "parked scooter", "shopping cart", "chair",
    "table", "desk", "stool", "bucket", "cable on floor", "car",
    "auto rickshaw", "bus", "truck", "motorcycle", "scooter", "bicycle", "van",
    "person", "child", "dog", "cow",
}
