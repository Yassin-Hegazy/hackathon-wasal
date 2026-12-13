"""Manual correspondences in 640 x 360 previews. All cameras fixed."""
import json
import numpy as np
from scipy.optimize import least_squares
cams=json.load(open('reference/cameras_F.json'))['cameras']
def project(i,p):
    c=cams[i]
    q=(np.asarray(p)-c['position_enu'])@c['R_cam_to_enu']
    return (q[..., :2]/q[...,2:]*[c['fx'],c['fy']]+[c['cx'],c['cy']])/3
labels={
 'deck':{36:(384,259),46:(337,247),56:(310,234),62:(301,205),66:(295,176),71:(278,104)},
 'eave':{36:(386,209),46:(340,183),56:(311,144),62:(304,86),66:(301,28)},
 'peak':{36:(336,193),46:(282,161),56:(218,112),62:(183,44)},
 'base':{46:(277,294),56:(216,301),62:(173,298),66:(130,299)},
 'cap':{36:(319,225),46:(247,193),56:(156,138),62:(47,33)},
 'tower':{71:(367,216),76:(377,205),82:(394,181),88:(409,143),94:(464,55)},
 'bridge':{76:(360,254),82:(369,247),88:(370,240),94:(390,226),98:(401,212),102:(427,184)},
 'end':{71:(318,262),76:(321,260),82:(322,253),88:(310,245),94:(305,229),98:(303,211),102:(295,177)},
 'sign':{76:(395,261),82:(429,247),88:(500,219)}
}
if __name__=='__main__':
 for k,points in labels.items():
    f=lambda p:np.concatenate([project(i,p)-xy for i,xy in points.items()])
    r=least_squares(f,[65 if k in ['tower','bridge','end','sign'] else -60,-10,10])
    print(k,r.x.round(2),np.round(r.fun,1))
