"""Stream v0.2 reference states and shuffle results to compare.mjs. Run with the prototype Python environment."""
import json,sys,subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[2]/'prototype'
sys.path.insert(0,str(root))
from ai.agents.brt import BRTPolicy
from core.engine.game_engine import GameEngine
from services.config_service import ConfigService
from random import Random

cfg=ConfigService(root)
rules,lib=cfg.load_game_rules(),cfg.load_trumps()
ai=BRTPolicy(rules)
shuffle=Random.shuffle
def record(self,seq):
    shuffle(self,seq)
    decks.append([getattr(c,'id',c) for c in seq])
Random.shuffle=record
def side(p):
    return [p.hp,p.hidden_card.value,[c.value for c in p.hand],[c.id for c in p.trump_hand],[c.card_id for c in p.active_trumps],next((c.payload['progress'] for c in p.active_trumps if c.card_id=='harvest'),0)]
proc=subprocess.Popen(['node','--experimental-strip-types',str(Path(__file__).with_name('compare.mjs'))],stdin=subprocess.PIPE,text=True)
for seed in range(100):
    decks,steps=[],[]
    g=GameEngine(rules,lib,seed)
    s=g.state
    while not s.match_over:
        r=s.round_state
        seat=r.current_player_id
        a=ai.act_public(g.get_observation(seat))
        steps.append([r.round_index,seat,r.target_score,r.current_damage,side(s.p1),side(s.p2),a.trump_index if a.action_type=='use_trump' else a.action_type])
        assert g.apply_action(seat,a).ok
        if r.settlement_pending:
            g.confirm_settlement('P1')
            g.confirm_settlement('P2')
    print(json.dumps([seed,decks,steps,[s.p1.hp,s.p2.hp]]),file=proc.stdin)
proc.stdin.close()
sys.exit(proc.wait())
