"""Immutable numerical defaults and adapters for the existing flat recipe keys."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MGNSettings:
    """Gamma in tenths, k and global weight in percent, sigmas in image pixels."""

    gamma: int = 32
    k: int = 70
    h: int = 70
    truncate: int = 3
    sigmas: tuple[float, ...] = (1.25, 2.5, 5., 10., 20., 40.)
    weights: tuple[float, ...] | None = None

    @classmethod
    def from_parameters(cls, params):
        """Accept JSON lists or in-process tuples, without retaining mutable lists."""
        weights = params.get('mgn_weights')
        return cls(gamma=params.get('mgn_gam', MGN.gamma),
                   k=params.get('mgn_k', MGN.k),
                   h=params.get('mgn_h', MGN.h),
                   truncate=params.get('mgn_trunc', MGN.truncate),
                   sigmas=tuple(params.get('mgn_sigmas', MGN.sigmas)),
                   weights=None if weights is None else tuple(weights))

    def scaled_bands(self, scale):
        """Convert native sigmas to target pixels, retaining the original divisor."""
        sigmas = tuple(s * scale for s in self.sigmas)
        bands = {'mgn_sigmas': sigmas}
        if scale < 1:
            omitted = [float(s) for s in sigmas if s < .5]
            if omitted:
                weights = self.weights if self.weights is not None else (1.,) * len(sigmas)
                if len(weights) != len(sigmas):
                    raise ValueError('MGN weights must match scales')
                bands['mgn_weights'] = tuple(0. if s < .5 else w for s, w in zip(sigmas, weights))
                bands['mgn_omitted_sigmas_px'] = omitted
        return bands


@dataclass(frozen=True, slots=True)
class LayerOpacities:
    """Percentage slider defaults for a reset, before starter presets are applied."""

    nrgf: int = 40
    fnrgf: int = 20
    rhef: int = 20
    nafe: int = 40
    mgn: int = 20
    wow: int = 10
    achf: int = 10
    tangential: int = 10
    larson_sekanina: int = 75


MGN = MGNSettings()
RESET_OPACITIES = LayerOpacities()
