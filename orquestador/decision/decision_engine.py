class DecisionEngine:

    def __init__(self, high_threshold=80, low_threshold=60,
                 consecutive_samples=3):

        self.high_threshold = high_threshold
        self.low_threshold = low_threshold
        self.consecutive_samples = consecutive_samples

        self.candidate = None
        self.counter = 0
        self.confirmed = False

    def evaluate(self, cpu_values):

        overloaded = [
            pop for pop, cpu in cpu_values.items()
            if cpu > self.high_threshold
        ]

        available = [
            pop for pop, cpu in cpu_values.items()
            if cpu < self.low_threshold
        ]

        # No hay ningún PoP sobrecargado
        if not overloaded:
            self._reset()
            return "SIN CAMBIOS: carga dentro de los límites."

        # Ambos PoPs están sobrecargados
        if len(overloaded) > 1:
            self._reset()
            return "ALERTA: ambos PoPs están sobrecargados."

        source = overloaded[0]

        # No hay ningún destino con suficiente capacidad
        if not available:
            self._reset()
            return f"ALERTA: {source} está sobrecargado, pero no hay destino disponible."

        # Elegimos el PoP con menor utilización de CPU
        target = min(available, key=lambda pop: cpu_values[pop])

        candidate = (source, target)

        # Comprobar si la recomendación se mantiene
        if candidate == self.candidate:
            self.counter += 1
        else:
            self.candidate = candidate
            self.counter = 1
            self.confirmed = False

        if self.counter < self.consecutive_samples:
            return (
                f"POSIBLE DESVÍO: {source} -> {target}. "
                f"Confirmación {self.counter}/{self.consecutive_samples}"
            )

        if not self.confirmed:
            self.confirmed = True
            return (
                f"RECOMENDACIÓN CONFIRMADA: desviar tráfico "
                f"de {source} hacia {target}."
            )

        return f"MANTENER RECOMENDACIÓN: {source} -> {target}."

    def _reset(self):
        self.candidate = None
        self.counter = 0
        self.confirmed = False
