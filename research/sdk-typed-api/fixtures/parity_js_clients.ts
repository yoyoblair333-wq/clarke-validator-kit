export type GenLayerClient<T> = Omit<Client<T>, "x"> & {
    readContract: (args: {address: Address; functionName: string; args?: unknown[]}) => Promise<unknown>;
    writeContract: (args: {address: Address; functionName: string; value?: bigint; gas?: bigint}) => Promise<unknown>;
    getTransaction: (args: {hash: TransactionHash}) => Promise<unknown>;
  } & StakingActions & VestingActions;
