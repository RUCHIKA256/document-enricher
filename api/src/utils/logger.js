export const logger = {
    info: (msg, ...args) => {
        if (typeof msg === 'object') {
            console.log(JSON.stringify({ level: 'info', time: new Date().toISOString(), ...msg }));
        } else {
            console.log(JSON.stringify({ level: 'info', time: new Date().toISOString(), message: msg, ...args }));
        }
    },
    error: (msg, ...args) => {
        if (typeof msg === 'object') {
            console.error(JSON.stringify({ level: 'error', time: new Date().toISOString(), ...msg }));
        } else {
            console.error(JSON.stringify({ level: 'error', time: new Date().toISOString(), message: msg, ...args }));
        }
    },
    warn: (msg, ...args) => {
        if (typeof msg === 'object') {
            console.warn(JSON.stringify({ level: 'warn', time: new Date().toISOString(), ...msg }));
        } else {
            console.warn(JSON.stringify({ level: 'warn', time: new Date().toISOString(), message: msg, ...args }));
        }
    }
};
