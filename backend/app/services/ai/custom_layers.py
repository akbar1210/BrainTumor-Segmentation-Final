from keras import layers


class AttentionGate(layers.Layer):
    def __init__(self, filters, **kwargs):
        super().__init__(**kwargs)

        self.filters = filters

        self.Wg = layers.Conv2D(
            filters,
            kernel_size=1,
            padding="same",
            use_bias=True,
            kernel_initializer="he_normal",
        )

        self.Wx = layers.Conv2D(
            filters,
            kernel_size=1,
            padding="same",
            use_bias=False,
            kernel_initializer="he_normal",
        )

        self.psi = layers.Conv2D(
            1,
            kernel_size=1,
            padding="same",
            use_bias=True,
            kernel_initializer="he_normal",
        )

        self.relu = layers.Activation("relu")
        self.sig = layers.Activation("sigmoid")

    def build(self, input_shape):
        x_shape, g_shape = input_shape

        # Build child convolution layers using their respective inputs.
        self.Wg.build(g_shape)
        self.Wx.build(x_shape)

        # Both projections produce the same spatial dimensions
        # and the configured number of filters.
        attention_shape = self.Wx.compute_output_shape(x_shape)
        self.psi.build(attention_shape)

        super().build(input_shape)

    def call(self, inputs):
        x, g = inputs

        act = self.relu(
            self.Wg(g) + self.Wx(x)
        )

        psi = self.sig(self.psi(act))

        return x * psi

    def get_config(self):
        config = super().get_config()
        config.update({
            "filters": self.filters
        })
        return config
