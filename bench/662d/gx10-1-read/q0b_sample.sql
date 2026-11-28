select ts, substr(json,1,1500) from ledger where source='model_gateway' order by id desc limit 2;
