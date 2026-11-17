import { LocalPayment as Gateway, PaymentGateway } from './payment';
export function submit(amount: number): number {
  const gateway: PaymentGateway = new Gateway();
  return gateway.charge(amount);
}
