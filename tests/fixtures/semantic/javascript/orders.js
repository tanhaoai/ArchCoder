const { charge } = require('./payment');
exports.submit = function submit(amount) { return charge(amount); };
