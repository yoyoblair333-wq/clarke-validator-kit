class PersistentContract(gl.Contract):
    minter: Address

    def __init__(self):
        self.minter = gl.message.sender_address
