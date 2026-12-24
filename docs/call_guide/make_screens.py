# One file per screen in screens/, and one list (screens.json) with its marker positions.
# Final version: put a real screenshot at the same file name and move the markers in screens.json.
import json
from PIL import Image
SRC="SCRATCH/shots/redesign/"
W,H=1449,2576
def P(*pts): return [[round(x/W*100,1),round(y/H*100,1)] for x,y in pts]
S={}
def add(key, design, label, pts=(), note=""):
    f=f"screens/{key}.jpg"
    if design:
        Image.open(SRC+design+"_1080x1920.png").convert("RGB").resize((900,1600),Image.LANCZOS).save(f,quality=86,optimize=True)
    S[key]={"file":f,"label":label,"note":note,"markers":P(*pts)}
pick="Drawing of a pick turn."
add("zip",None,"Picture to add: the zip file, unpacked")
add("warning",None,"Picture to add: the Windows warning")
add("installer",None,"Picture to add: the installer window")
add("first_start","01_first_start","First start",[(1225,62),(720,2475)])
add("heroes_file","01_first_start","Bring in your heroes",[(130,1565),(495,1567),(135,1337)])
add("heroes_tap","01_first_start","Without Fribbels",[(130,2242),(130,1770)])
add("take_heroes",None,"Picture to add: the question “Take these heroes?”")
add("check_heroes","06_heroes","Your heroes",[(62,624),(605,740),(590,2078),(590,2375),(712,198)])
add("style","01b_first_start_style",  "Playstyle and league",[(80,635),(80,1845),(912,2448)])
add("home","02_home","Home",[(352,1182),(1297,55),(398,1315)])
add("who_first",None,"Picture to add: the question “Who picks first?”")
add("preban_mine","03_live_draft","Pre-bans",[(27,190),(60,2418),(1195,58)],pick+" Now the big words say YOUR PRE-BANS.")
add("preban_theirs","03_live_draft","Their pre-bans",[(27,190),(1240,432),(60,2418)],pick+" Now the big words say THEIR PRE-BANS.")
add("my_pick","03_live_draft","Your pick",[(27,190),(60,800),(60,1750),(60,2418)])
add("why","03_live_draft","Why, and mistakes",[(1288,853),(1195,58),(60,2418),(372,2517)])
add("their_pick","03_live_draft","The opponent picks",[(27,190),(230,640),(60,2418)],pick+" Now the big words say OPPONENT PICKS.")
add("third","03_live_draft","The third pick",[(615,400),(615,640),(112,1552)])
add("later_picks","03_live_draft","The other picks",[(575,58),(230,410),(1240,430)])
add("ban_mine","03_live_draft","Your ban",[(27,190),(60,800),(1195,58)],pick+" Now the big words say BAN THIS.")
add("ban_theirs","03_live_draft","Their ban",[(27,190),(230,410),(1195,58)],pick+" Now the big words say WHOM DID THEY BAN?")
add("place","04_after_draft_plan","Before the fight",[(525,330),(62,1472),(372,2455),(52,58)])
add("result","05_after_draft_result","After the fight",[(64,1035),(64,1350),(64,2450),(1112,2450)])
add("meta","07_meta","The Meta page",[(615,55),(1205,197),(62,400),(62,1488),(62,2485)])
add("report","08_settings","Settings",[(1222,1552),(1135,1360),(1117,780),(105,1803)])
add("help","09_help","Help",[(1188,1075),(118,1668),(64,2413)])
json.dump(S,open("screens.json","w"),indent=1,ensure_ascii=False)
