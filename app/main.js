(function () {
    var clips = [{file:'2d',mode:0},{file:'sbs',mode:2},{file:'tab',mode:1},{file:'sbs-tagged',mode:2,tagged:true},{file:'tab-tagged',mode:1,tagged:true},{file:'nasa-moon',mode:2,external:true}];
    var names = ['Off','Top/bottom','Side-by-side'];
    var selected = 0, engine = 'Native', widget, keys, player, screen, video, anchor;
    var active = false, paused = false, preview = false, mode = 0, pos = 0, duration = 0;
    var modeLog = '', logs = [], timer = null, modeApplied = false, savedMode = null;
    var nativeReady = false, sef = null, sefOpen = false;
    var modeTimer=null, modeEpoch=0, winningBackend='direct', rawPos=0, rawDuration=0, startTime=0, beacons=[];
    function el(id) { return document.getElementById(id); }
    function label(id, value) { el(id).textContent = value; }
    function visible(id, yes) { el(id).style.display = yes ? 'block' : 'none'; }
    function log(msg) {
        logs.push(String(msg));
        if (logs.length > 5) { logs.shift(); }
        if (window.SUPERAPP_MEDIA && typeof Image!=='undefined') {
            var beacon=new Image(); beacons.push(beacon); if(beacons.length>20){beacons.shift();}
            beacon.src=window.SUPERAPP_MEDIA.replace(/media\/$/,'')+'diagnostic?event='+encodeURIComponent(String(msg))+'&t='+new Date().getTime();
        }
        label('result', logs.join(' | '));
    }
    function drawMenu() {
        for (var i=0; i<clips.length; i++) { el('choice'+i).className = 'choice'+(i===selected?' active':''); }
        label('engine','Engine: '+engine);
    }
    function hud(msg) {
        label('playStatus',engine+' | '+(paused?'Paused':'Playing')+' | '+Math.floor(pos/1000)+'s'+(duration?' / '+Math.floor(duration/1000)+'s':'')+' | 3D '+names[mode]+' | '+(msg||modeLog));
        visible('hud', preview || (mode===0 && !!msg));
    }
    function clearTimer() { if (timer!==null) { window.clearTimeout(timer); timer=null; } }
    function checkResult(ret, op) {
        if (ret===false || (typeof ret==='number' && ret<0)) { throw new Error(op+' returned '+ret); }
        return ret;
    }
    function screenCall(name, arg, backend) {
        if (backend==='sef') {
            if (!sefOpen) { sef.Open('Screen','1.003','Screen'); sefOpen=true; }
            return typeof arg==='undefined'?sef.Execute(name):sef.Execute(name,arg);
        }
        return typeof arg==='undefined'?screen[name]():screen[name](arg);
    }
    function cancelMode() {
        modeEpoch++;
        if (modeTimer!==null) { window.clearTimeout(modeTimer); modeTimer=null; }
    }
    function applyMode(m, autoDelay) {
        cancelMode(); modeApplied=true;
        var epoch=modeEpoch;
        function later(fn,ms) {
            modeTimer=window.setTimeout(function(){modeTimer=null;if(active&&epoch===modeEpoch){fn();}},ms);
        }
        function attempt(backend, retries) {
            var ret, check, supported;
            try {
                var current=screenCall('Get3DEffectMode',undefined,backend);
                if (Number(current)===m) {
                    winningBackend=backend; modeLog=backend+' already mode '+current; log(modeLog); return;
                }
                supported=screenCall('Flag3DEffectSupport',undefined,backend);
                check=screenCall('Check3DEffectMode',m,backend);
                if (Number(supported)<=0||Number(check)<=0) { throw new Error('support='+supported+' check='+check); }
                ret=screenCall('Set3DEffectMode',m,backend);
                log(backend+' mode='+m+' support='+supported+' check='+check+' set='+ret);
            } catch(e) {
                log(backend+' 3D error: '+(e.message||e));
                if(backend==='direct'){later(function(){attempt('sef',0);},500);}
                else{modeLog='3D unavailable: '+(e.message||e);log(modeLog);}
                return;
            }
            function read(second) {
                var actual;
                try {actual=screenCall('Get3DEffectMode',undefined,backend);}
                catch(e){actual='error '+(e.message||e);}
                modeLog=backend+' target='+m+' set='+ret+' read='+actual;
                log(modeLog);
                if(Number(actual)===m){winningBackend=backend;return;}
                if(!second){later(function(){read(true);},1200);return;}
                if(retries>0){later(function(){attempt(backend,retries-1);},300);}
                else if(backend==='direct'){later(function(){attempt('sef',0);},300);}
                else{modeLog='3D not confirmed: '+modeLog;log(modeLog);}
            }
            later(function(){read(false);},700);
        }
        later(function(){
            // Tagged clips get extra time to let the decoder recognize the SEI before requesting a mode.
            attempt('direct',1);
        },autoDelay||100);
    }
    function restoreMode() {
        cancelMode();
        var target=savedMode!==null?savedMode:0;
        try {screenCall('Set3DEffectMode',target,winningBackend);}
        catch(e){log('3D restore failed; use TV menu');}
        savedMode=null;
    }
    function displayArea() {
        var x=preview?160:0, y=preview?40:0, w=preview?640:960, h=preview?360:540;
        if (engine==='Native') { checkResult(player.SetDisplayArea(x,y,w,h),'SetDisplayArea'); }
        else {
            video.style.left=x+'px'; video.style.top=y+'px';
            video.style.width=w+'px'; video.style.height=h+'px';
        }
    }
    function stop(reason) {
        if (!active) { return; }
        active=false; clearTimer(); cancelMode();
        var last=modeLog;
        restoreMode();
        try {
            if (engine==='Native') { player.Stop(); }
            else { video.pause(); video.removeAttribute('src'); video.load(); }
        } catch(e) { log('Stop: '+(e.message||e)); }
        visible('htmlPlayer',false); visible('hud',false); visible('menu',true);
        if (reason) { log(reason+' elapsed '+Math.floor((new Date().getTime()-startTime)/1000)+'s; native raw pos='+rawPos+' duration='+rawDuration); }
        if (last) { log(last); }
        drawMenu(); anchor.focus();
    }
    function failure(msg) { if (active) { stop('ERROR '+msg); } }
    function setNativeDuration() {
        rawDuration=Number(player.GetDuration())||0;
        duration=clips[selected].external?(rawDuration>0?rawDuration:0):(rawDuration>0&&rawDuration<30000?rawDuration:20000);
    }
    function ready() {
        if (!active) { return; }
        clearTimer();
        if (engine==='Native') {
            try { setNativeDuration(); } catch(ignore) {}
        }
        if (!modeApplied) {
            if (mode!==0 || (savedMode!==null && savedMode!==0)) { applyMode(mode,clips[selected].tagged?3000:1000); }
            else { modeApplied=true; }
        }
        hud('Ready');
        if (!preview) { visible('hud',mode===0); }
    }
    function start() {
        if (active) { return; }
        if (!window.SUPERAPP_MEDIA) { log('Missing runtime-config.js; deploy with deploy.py'); return; }
        logs=[]; modeLog=''; modeApplied=false; mode=clips[selected].mode;
        active=true; paused=false; preview=false; pos=0; duration=0; rawPos=0; rawDuration=0; startTime=new Date().getTime(); winningBackend='direct';
        log('Start '+clips[selected].file+' '+engine);
        try { var old=Number(screenCall('Get3DEffectMode')); savedMode=(old>=0 && old<=7)?old:null; } catch(ignore) { savedMode=null; }
        visible('menu',false);
        var clip=clips[selected];
        var url=clip.external?window.SUPERAPP_NASA_URL:window.SUPERAPP_MEDIA+clip.file+'.mp4';
        if(!url){failure('Missing video URL');return;}
        log('URL '+url);
        var timeout=clip.external?60000:20000;
        timer=window.setTimeout(function(){failure('No playback readiness after '+(timeout/1000)+' seconds');},timeout);
        try {
            if (engine==='Native') {
                if (!nativeReady) { throw new Error('Native callbacks could not be installed'); }
                displayArea();
                checkResult(player.Play(url),'Play');
            } else {
                visible('htmlPlayer',true); displayArea(); video.src=url;
                var promise=video.play();
                if (promise && promise.catch) { promise.catch(function(e){failure(e.message);}); }
            }
            hud('Connecting');
        } catch(e) { failure(e.message||e); }
    }
    function togglePause() {
        try {
            if (engine==='Native') {
                if (paused) { checkResult(player.Resume(),'Resume'); }
                else { checkResult(player.Pause(),'Pause'); }
            } else { if (paused) { video.play(); } else { video.pause(); } }
            paused=!paused; log(paused?'Pause requested':'Resume requested'); hud('Control OK');
        } catch(e) { hud('Control failed: '+(e.message||e)); log(e.message||e); }
    }
    function seek(delta) {
        try {
            if (engine==='Native') {
                if (delta>0) { checkResult(player.JumpForward(delta),'JumpForward'); }
                else { checkResult(player.JumpBackward(-delta),'JumpBackward'); }
            } else { video.currentTime=Math.max(0, Math.min(video.duration||999,video.currentTime+delta)); }
            log('Seek '+delta+'s requested'); hud('Seek '+delta+'s');
        } catch(e) { log('Seek failed: '+(e.message||e)); hud('Seek error'); }
    }
    function togglePreview() {
        try {
            preview=!preview; displayArea();
            if (preview && mode!==0) { applyMode(0); }
            else if (!preview && mode!==0) { applyMode(mode); }
            // Keep the video plane transparent even in preview; HUD supplies the background.
            document.body.style.backgroundColor='transparent';
            hud(preview?'Preview':'Fullscreen');
            if (!preview && mode!==0) { visible('hud',false); }
            log(preview?'Preview requested':'Fullscreen requested');
        } catch(e) { log('Display area failed: '+(e.message||e)); hud('Display error'); }
    }
    function cycleMode() {
        mode=(mode+1)%3;
        if (!preview) { applyMode(mode); }
        hud('Mode '+names[mode]);
        if (!preview && mode!==0) { visible('hud',false); }
    }
    function nativeOnly(f) { return function(v){ if (active && engine==='Native') { f(v); } }; }
    window.SuperappEvents = {
        bufferStart:nativeOnly(function(){hud('Buffering');}),
        bufferProgress:nativeOnly(function(v){hud('Buffering '+v+'%');}),
        bufferEnd:nativeOnly(ready),
        streamInfo:nativeOnly(function(){try{setNativeDuration();log('Native duration raw='+rawDuration);}catch(ignore){}}),
        progress:nativeOnly(function(v){rawPos=Number(v)||0;pos=clips[selected].external?(rawPos>=0&&(!duration||rawPos<=duration+1000)?rawPos:new Date().getTime()-startTime):(rawPos>=0&&rawPos<=30000?rawPos:Math.min(20000,new Date().getTime()-startTime)); if (!modeApplied) {ready();} if (preview||mode===0) {hud('');}}),
        ended:nativeOnly(function(){stop('Playback completed');}),
        renderError:nativeOnly(function(v){failure('Render '+v);}),
        connectionError:nativeOnly(function(v){failure('Connection '+v);}),
        networkError:nativeOnly(function(v){failure('Network '+v);}),
        notFound:nativeOnly(function(v){failure('Stream not found '+v);}),
        authError:nativeOnly(function(v){failure('Authentication '+v);})
    };
    function configureNative() {
        try {
            player.OnBufferingStart='SuperappEvents.bufferStart';
            player.OnBufferingProgress='SuperappEvents.bufferProgress';
            player.OnBufferingComplete='SuperappEvents.bufferEnd';
            player.OnStreamInfoReady='SuperappEvents.streamInfo';
            player.OnCurrentPlayTime='SuperappEvents.progress';
            player.OnRenderingComplete='SuperappEvents.ended';
            player.OnRenderError='SuperappEvents.renderError';
            player.OnConnectionFailed='SuperappEvents.connectionError';
            player.OnNetworkDisconnected='SuperappEvents.networkError';
            player.OnStreamNotFound='SuperappEvents.notFound';
            player.OnAuthenticationFailed='SuperappEvents.authError';
            nativeReady=true;
        } catch(e) { log('Native callback setup failed: '+(e.message||e)); }
    }
    function configureHTML() {
        video.addEventListener('playing',function(){if(active&&engine==='HTML5'){ready();}},false);
        video.addEventListener('timeupdate',function(){if(active&&engine==='HTML5'){pos=video.currentTime*1000;duration=video.duration*1000||0;if(preview||mode===0){hud('');}}},false);
        video.addEventListener('ended',function(){if(active&&engine==='HTML5'){stop('Playback completed');}},false);
        video.addEventListener('error',function(){if(active&&engine==='HTML5'){failure('HTML5 media error '+(video.error?video.error.code:'unknown'));}},false);
    }
    function keyIs(k,n,fallback) { return k===(keys&&typeof keys[n]!=='undefined'?keys[n]:fallback); }
    function keydown(e) {
        e=e||window.event; var k=e.keyCode;
        if (keyIs(k,'KEY_RETURN',27)||keyIs(k,'KEY_EXIT',-1)) {
            if (widget) { widget.blockNavigation(e); }
            if (active) { stop('Stopped'); }
            else if (widget) { widget.sendReturnEvent(); }
        } else if (active) {
            if (keyIs(k,'KEY_ENTER',13)) { togglePause(); }
            else if (keyIs(k,'KEY_PAUSE',-1)) { if (!paused) { togglePause(); } }
            else if (keyIs(k,'KEY_PLAY',-1)) { if (paused) { togglePause(); } }
            else if (keyIs(k,'KEY_LEFT',37)||keyIs(k,'KEY_REWIND',-1)) { seek(-5); }
            else if (keyIs(k,'KEY_RIGHT',39)||keyIs(k,'KEY_FF',-1)) { seek(5); }
            else if (keyIs(k,'KEY_UP',38)) { cycleMode(); }
            else if (keyIs(k,'KEY_DOWN',40)) { togglePreview(); }
            else if (keyIs(k,'KEY_STOP',-1)) { stop('Stopped'); }
            else { return true; }
        } else {
            if (keyIs(k,'KEY_UP',38)) { selected=(selected+clips.length-1)%clips.length; }
            else if (keyIs(k,'KEY_DOWN',40)) { selected=(selected+1)%clips.length; }
            else if (keyIs(k,'KEY_LEFT',37)||keyIs(k,'KEY_RIGHT',39)) { engine=engine==='Native'?'HTML5':'Native'; }
            else if (keyIs(k,'KEY_ENTER',13)) { start(); }
            else { return true; }
            drawMenu();
        }
        return false;
    }
    window.onload=function(){
        if (typeof Common!=='undefined') {widget=new Common.API.Widget();keys=new Common.API.TVKeyValue();}
        player=el('nativePlayer'); screen=el('nativeScreen'); sef=el('sefScreen'); video=el('htmlPlayer'); anchor=el('keys');
        configureNative(); configureHTML(); anchor.onkeydown=keydown; drawMenu();
        if (widget) {widget.sendReadyEvent();} else {engine='HTML5';drawMenu();}
        anchor.focus();
    };
    window.onunload=function(){if(active){stop('Exit');}if(sefOpen){try{sef.Close();}catch(ignore){}}};
}());
