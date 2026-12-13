"""The reviewer may cite every frame the supported clips actually produce."""
import pytest
from pydantic import ValidationError
from studio.semantic_review import Assessment, CHECKS, Finding


@pytest.mark.parametrize('frame_count', [33, 49])
def test_assessment_accepts_all_sampled_frame_citations(frame_count):
    finding = {'verdict': 'pass', 'confidence': .95, 'frames': list(range(frame_count)),
               'evidence': 'Identidade e objetos consistentes nos quadros citados.', 'correction': ''}
    assessment = Assessment.model_validate({check: finding for check in CHECKS})
    assert all(item['frames'] == list(range(frame_count)) for item in assessment.model_dump().values())


@pytest.mark.parametrize('frames', [[], list(range(50))])
def test_finding_rejects_citation_counts_outside_supported_evidence(frames):
    with pytest.raises(ValidationError):
        Finding(verdict='pass', confidence=.95, frames=frames,
                evidence='Identidade e objetos consistentes nos quadros citados.', correction='')
