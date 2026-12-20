(function () {
    var count = 0, widget = null, keys = null;
    window.onload = function () {
        if (typeof Common !== 'undefined') {
            widget = new Common.API.Widget();
            keys = new Common.API.TVKeyValue();
        }
        var anchor = document.getElementById('keys');
        anchor.onkeydown = function (e) {
            e = e || window.event;
            var k = e.keyCode;
            if (k === (keys ? keys.KEY_RETURN : 27)) {
                if (widget) { widget.blockNavigation(e); widget.sendReturnEvent(); }
                return false;
            }
            if (widget && k === keys.KEY_EXIT) {
                widget.sendExitEvent();
                return false;
            }
            if (k === (keys ? keys.KEY_LEFT : 37)) { count--; }
            else if (k === (keys ? keys.KEY_RIGHT : 39) ||
                     k === (keys ? keys.KEY_ENTER : 13)) { count++; }
            else { return true; }
            document.getElementById('counter').innerHTML = String(count);
            document.getElementById('status').innerHTML = 'Remote key received: ' + k;
            return false;
        };
        if (widget) { widget.sendReadyEvent(); }
        anchor.focus();
    };
}());
