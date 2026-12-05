class PersistentContract(gl.Contract):
    storage: DynArray[str]

    @gl.public.view
    def get_complete_storage(self) -> collections.abc.Sequence[str]:
        return self.storage
