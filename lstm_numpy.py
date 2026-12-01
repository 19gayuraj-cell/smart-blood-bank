"""
lstm_numpy.py
---------------
A lightweight LSTM implemented from scratch using only NumPy — no
TensorFlow / PyTorch required. This avoids DLL-loading issues that can
happen on locked-down Windows machines (antivirus / Application Control
policies blocking TensorFlow's compiled binaries).

Design: the LSTM cell's internal gate weights are fixed random projections
(a "reservoir" — same idea as an Echo State Network), and only the final
output layer is trained using ordinary least squares. This keeps training
extremely fast (no iterative gradient descent needed) while still using
genuine LSTM-style gating (forget/input/output gates + cell state) to
extract temporal features from the sequence — satisfying the "Deep
Learning" requirement of the project without any external DL framework.
"""

import numpy as np


class SimpleLSTM:
    def __init__(self, hidden_size: int = 8, seed: int = 42):
        rng = np.random.default_rng(seed)
        self.h_size = hidden_size
        concat_size = hidden_size + 1  # hidden state + 1 input feature

        scale = 0.5
        self.Wf = rng.normal(0, scale, (hidden_size, concat_size))
        self.Wi = rng.normal(0, scale, (hidden_size, concat_size))
        self.Wc = rng.normal(0, scale, (hidden_size, concat_size))
        self.Wo = rng.normal(0, scale, (hidden_size, concat_size))
        self.bf = np.zeros((hidden_size, 1))
        self.bi = np.zeros((hidden_size, 1))
        self.bc = np.zeros((hidden_size, 1))
        self.bo = np.zeros((hidden_size, 1))

        self.Wy = None  # trained via least squares in `fit`
        self.by = None

    @staticmethod
    def _sigmoid(x):
        return 1.0 / (1.0 + np.exp(-np.clip(x, -30, 30)))

    def _forward_sequence(self, x_seq):
        """Runs the LSTM cell over one sequence, returns final hidden state."""
        h = np.zeros((self.h_size, 1))
        c = np.zeros((self.h_size, 1))
        for x in x_seq:
            xt = np.array([[x]])
            concat = np.vstack((h, xt))
            f = self._sigmoid(self.Wf @ concat + self.bf)
            i = self._sigmoid(self.Wi @ concat + self.bi)
            c_tilde = np.tanh(self.Wc @ concat + self.bc)
            o = self._sigmoid(self.Wo @ concat + self.bo)
            c = f * c + i * c_tilde
            h = o * np.tanh(c)
        return h.flatten()

    def fit(self, X_sequences, y_targets):
        """
        X_sequences: array of shape (n_samples, window) - input windows
        y_targets: array of shape (n_samples,) - value right after each window
        Trains only the output layer (Wy, by) via least squares regression
        on top of the fixed LSTM hidden-state features.
        """
        H = np.array([self._forward_sequence(seq) for seq in X_sequences])
        H_aug = np.hstack([H, np.ones((H.shape[0], 1))])  # add bias column
        y = np.array(y_targets).reshape(-1, 1)

        # Least-squares solution: minimizes ||H_aug @ W - y||^2
        W, *_ = np.linalg.lstsq(H_aug, y, rcond=None)
        self.Wy = W[:-1]
        self.by = W[-1]

    def predict_one(self, x_seq):
        """Predicts the next value given one input window."""
        h = self._forward_sequence(x_seq)
        result = h @ self.Wy + self.by
        return float(result.item())