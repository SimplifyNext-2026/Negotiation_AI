from fastapi import APIRouter
from backend.app.orchestrator import reset_demo_state
from backend.app.persistence.database import store
from backend.app.simulator.broker import load_scenarios

router = APIRouter(prefix='/api/simulator', tags=['simulator'])


@router.post('/reset')
def reset():
    return reset_demo_state()


@router.get('/status')
def status():
    return {'mode': 'simulator', 'scenarios': list(load_scenarios().values()),
            'conversations': len(store.negotiations), 'pending_replies': len(store.pending_replies),
            'deals': len(store.deals)}
