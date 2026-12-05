export interface StakingActions {
  jsOnly: (args: {validator: Address}) => Promise<void>;
}
