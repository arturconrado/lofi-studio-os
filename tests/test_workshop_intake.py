import uuid
import pytest
from pydantic import ValidationError

from studio.visual_workshop import Character, Clip, Draft
from studio.workshop_api import validate_intake_proposal


def draft():
    return Draft(
        name='Natal', minutes=60, theme='', scene='Cena a definir', scene_motion='',
        characters=[Character(name='Personagem', description='Identidade aprovada')],
        base=Clip(name='Base tranquila', motion='Loop suave'),
    )


def proposal():
    return {
        'theme': 'Lo-fi natalino junto à janela',
        'scene': 'Quarto de estudo aconchegante, paleta quente e neve discreta do lado de fora.',
        'scene_motion': 'Luz e neve com movimento lento; enquadramento e identidade permanecem fixos.',
        'base_motion': 'Respiração e vapor sutis; retorna à pose inicial em oito segundos.',
        'insertions': [
            {'name': f'Momento {n}', 'motion': 'A personagem observa um detalhe e retorna à pose-base.', 'minute': n * 5}
            for n in range(8)
        ],
        'rationale': 'Detalhes sazonais pontuais preservam a atmosfera lo-fi.',
    }


def test_intake_proposal_is_validated_as_eight_non_overlapping_clips():
    result = validate_intake_proposal(proposal(), draft())
    assert len(result['insertions']) == 8


@pytest.mark.parametrize('change', [
    lambda p: p.update(insertions=p['insertions'][:7]),
    lambda p: p['insertions'][2].update(minute=6),
    lambda p: p['insertions'][1].update(name=p['insertions'][0]['name']),
    lambda p: p['insertions'][0].update(minute=60),
])
def test_intake_proposal_rejects_invalid_schedule(change):
    value = proposal()
    change(value)
    with pytest.raises((ValidationError, ValueError)):
        validate_intake_proposal(value, draft())


def test_intake_proposal_does_not_overwrite_projects_with_generated_media():
    current = draft()
    current.base.image_id = uuid.UUID('9dcbf190-84c0-4bc3-a981-aab7c8827821')
    with pytest.raises(ValueError, match='mídia gerada'):
        validate_intake_proposal(proposal(), current)
