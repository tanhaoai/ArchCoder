export interface PaymentGateway {
  charge(amount: number): number;
}
export class LocalPayment implements PaymentGateway {
  charge(amount: number): number { return amount; }
}
